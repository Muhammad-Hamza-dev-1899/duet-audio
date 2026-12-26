#!/usr/bin/python3
"""Duet • share Ubuntu desktop audio with two pairs of Bluetooth headphones."""

import signal
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk, Pango

from audio import AudioError, Share
from headphones import connect_outputs, discover

ASSETS = Path(__file__).resolve().parent / "assets"
APP_ID = "io.local.Duet"


def row(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)


def column(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def label(text, style):
    widget = Gtk.Label(label=text)
    widget.add_css_class(style)
    return widget


def icon(name, size=16):
    widget = Gtk.Image.new_from_icon_name(name + "-symbolic")
    widget.set_pixel_size(size)
    return widget


def button_content(name, text):
    content = row(8)
    content.set_halign(Gtk.Align.CENTER)
    content.append(icon(name))
    content.append(Gtk.Label(label=text))
    return content


def choose_pair(devices, previous):
    """Keep each choice stable across refreshes, filling only open slots."""
    available = {h.address: h for h in devices}
    chosen = [available.pop(h.address, None) if h else None for h in previous]
    rest = iter(available.values())
    return [h or next(rest, None) for h in chosen]


class Slot(Gtk.Box):
    def __init__(self, window, index):
        super().__init__()
        self.window = window
        self.index = index
        self.add_css_class("slot")
        self.add_css_class("lavender" if index == 0 else "mint")
        self.picker = Gtk.MenuButton(hexpand=True)
        self.append(self.picker)
        content = row(14)
        self.badge = icon("audio-headphones", 23)
        self.badge.set_valign(Gtk.Align.CENTER)
        self.badge.add_css_class("badge")
        content.append(self.badge)
        details = column(3)
        details.set_hexpand(True)
        details.set_valign(Gtk.Align.CENTER)
        self.name = label("", "name")
        self.state = label("", "state")
        for line in (self.name, self.state):
            line.set_halign(Gtk.Align.START)
            line.set_ellipsize(Pango.EllipsizeMode.END)
            line.set_max_width_chars(28)
            details.append(line)
        content.append(details)
        self.arrow = icon("go-down")
        self.arrow.add_css_class("arrow")
        content.append(self.arrow)
        self.picker.set_child(content)
        self.menu = Gtk.Popover()
        self.picker.set_popover(self.menu)
        self.menu_key = None
        self.controls = row(6)
        self.controls.add_css_class("levels")
        self.controls.set_valign(Gtk.Align.CENTER)
        self.append(self.controls)
        self.lower = Gtk.Button(child=icon("list-remove"))
        self.raise_level = Gtk.Button(child=icon("list-add"))
        self.unmute = Gtk.Button(label="Unmute")
        self.percent = label("", "percent")
        self.percent.set_width_chars(4)
        for widget in (self.lower, self.percent, self.raise_level, self.unmute):
            self.controls.append(widget)
        self.lower.connect("clicked", self.adjust, "5%-")
        self.raise_level.connect("clicked", self.adjust, "5%+")
        self.unmute.connect("clicked", self.adjust, "unmute")

    def adjust(self, button, change):
        address = self.window.pair[self.index].address
        self.window.change_level(address, change)

    def update(self, window):
        device = window.pair[self.index]
        other = window.pair[1 - self.index]
        linked = window.active and device is not None and device.address in window.links
        self.controls.set_visible(linked)
        self.controls.set_sensitive(not window.busy)
        if device:
            text = device.name
            state = "Connected" if device.connected else "Paired · Disconnected"
            if window.active:
                state = "Sharing audio" if linked else "Connection lost"
            if linked:
                percent, muted = window.links[device.address]
                self.percent.set_text(f"{percent}%")
                self.lower.set_sensitive(percent > 0)
                self.raise_level.set_sensitive(percent < 100)
                self.lower.set_tooltip_text(f"Lower volume for {text}")
                self.raise_level.set_tooltip_text(f"Raise volume for {text}")
                self.unmute.set_visible(muted)
                for widget in (self.lower, self.percent, self.raise_level):
                    widget.set_visible(not muted)
                if muted or percent == 0:
                    state = "Muted" if muted else "Volume is at zero"
            if sum(h.name == text for h in window.devices) > 1:
                state += "  ·  " + device.address[-5:]
        else:
            text = ("First pair", "Second pair")[self.index]
            state = "Choose a paired set" if len(window.devices) >= 2 else "Pair in Bluetooth settings"
        self.name.set_text(text)
        self.state.set_text(state)
        self.set_tooltip_text(device.name + "  ·  " + device.address if device else state)
        self.state.remove_css_class("connected")
        if (linked and percent and not muted) or (device and device.connected and not window.active):
            self.state.add_css_class("connected")
        self.badge.set_from_icon_name("audio-headphones-symbolic" if device else "list-add-symbolic")
        self.arrow.set_visible(not window.active)
        self.picker.set_sensitive(not (window.active or window.busy))
        key = (window.devices, device, other)
        if self.menu_key == key:
            return
        self.menu_key = key
        choices = column(3)
        for h in window.devices:
            button = Gtk.Button()
            button.add_css_class("flat")
            item = row(10)
            item.append(icon("object-select" if h == device else "audio-headphones"))
            title = label(h.name, "choice")
            title.set_ellipsize(Pango.EllipsizeMode.END)
            title.set_max_width_chars(22)
            title.set_hexpand(True)
            title.set_xalign(0)
            item.append(title)
            item.append(label(h.address[-5:], "state"))
            button.set_child(item)
            button.set_sensitive(h != other)
            button.connect("clicked", self.pick, h)
            choices.append(button)
        if window.devices:
            choices.append(Gtk.Separator())
        add = Gtk.Button()
        add.add_css_class("flat")
        add.set_child(button_content("list-add", "Pair new headphones"))
        add.connect("clicked", self.pair_new)
        choices.append(add)
        self.menu.set_child(choices)

    def pick(self, button, device):
        self.picker.popdown()
        self.window.pair[self.index] = device
        self.window.error = ""
        self.window.render()

    def pair_new(self, button):
        self.picker.popdown()
        self.window.settings()


class DuetWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Duet", resizable=False)
        self.set_default_size(480, -1)
        self.add_css_class("duet")
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.cancel = Gio.Cancellable()
        self.share = Share()
        self.pair = [None, None]
        self.devices = []
        self.links = {}
        self.powered = self.active = self.polling = self.closing = False
        self.busy = self.error = self.scan_error = ""
        self.initial = True
        self.start_requested = False

        header = Gtk.HeaderBar()
        header.set_decoration_layout(":minimize,close")
        header.set_title_widget(Gtk.Box())
        brand = row(8)
        logo = Gtk.Image.new_from_file(str(ASSETS / "duet.svg"))
        logo.set_pixel_size(34)
        brand.append(logo)
        brand.append(label("Duet", "brand"))
        header.pack_start(brand)
        bluetooth = Gtk.Button()
        bluetooth.set_child(button_content("bluetooth", "Bluetooth"))
        bluetooth.set_tooltip_text("Open Ubuntu Bluetooth settings")
        bluetooth.add_css_class("settings")
        bluetooth.connect("clicked", self.settings)
        header.pack_end(bluetooth)
        self.set_titlebar(header)

        body = column()
        body.add_css_class("body")
        self.set_child(body)
        art = Gtk.Picture.new_for_filename(str(ASSETS / "listen.svg"))
        art.set_size_request(380, 142)
        art.set_halign(Gtk.Align.CENTER)
        art.set_content_fit(Gtk.ContentFit.CONTAIN)
        art.set_valign(Gtk.Align.CENTER)
        body.append(art)
        self.heading = label("", "heading")
        self.hint = label("", "hint")
        self.hint.set_wrap(True)
        self.hint.set_max_width_chars(50)
        self.hint.set_justify(Gtk.Justification.CENTER)
        body.append(self.heading)
        body.append(self.hint)

        section = row()
        section.add_css_class("section")
        title = label("Headphones", "title")
        title.set_xalign(0)
        title.set_hexpand(True)
        section.append(title)
        self.count = label("", "count")
        section.append(self.count)
        body.append(section)
        self.slots = [Slot(self, i) for i in range(2)]
        for slot in self.slots:
            body.append(slot)

        self.alert = label("", "alert")
        self.alert.set_wrap(True)
        self.alert.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.alert.set_max_width_chars(46)
        self.alert.set_xalign(0)
        body.append(self.alert)

        actions = row(10)
        actions.add_css_class("actions")
        self.extra = Gtk.Button()
        self.primary = Gtk.Button()
        self.extra.add_css_class("secondary")
        self.primary.add_css_class("primary")
        for button in (self.extra, self.primary):
            button.set_hexpand(True)
            actions.append(button)
        self.extra.connect("clicked", self.secondary_action)
        self.primary.connect("clicked", self.main_action)
        body.append(actions)
        self.render()
        self.timer = GLib.timeout_add_seconds(2, self.refresh)
        self.refresh()

    def settings(self, *unused):
        try:
            subprocess.Popen(["gnome-control-center", "bluetooth"])
            self.error = ""
        except OSError:
            self.error = "Open Ubuntu Settings → Bluetooth to pair both sets."
        self.render()

    def render(self):
        count = sum(h is not None for h in self.pair)
        for slot in self.slots:
            slot.update(self)
        title = "Listen together"
        hint = "Play the same audio on two pairs of Bluetooth headphones."
        action = ("insert-link", "Connect & share")
        count_text = f"{count} of 2 selected"
        if self.initial:
            action = ("view-refresh", "Finding headphones…")
        elif self.active:
            title = "Sharing audio" if len(self.links) == 2 else "Connection lost"
            hint = ("Keep Duet open while you listen. You can minimize it."
                    if len(self.links) == 2 else "Turn on both sets, then reconnect to resume sharing.")
            action = ("media-playback-stop", "Stop sharing")
            count_text = f"{len(self.links)} of 2 linked"
            extra = (("audio-volume-medium", "Test sound") if len(self.links) == 2
                     else ("view-refresh", "Reconnect"))
            self.extra.set_child(button_content(*extra))
        elif not self.powered or self.scan_error:
            action = ("bluetooth", "Open Bluetooth settings")
            hint = "Turn on Bluetooth to connect both pairs of headphones."
        elif count < 2:
            action = ("list-add", "Pair another set" if count else "Pair headphones")
        elif all(h.connected for h in self.pair):
            action = ("insert-link", "Start sharing")

        self.heading.set_text(title)
        self.hint.set_text(hint)
        self.count.set_text(count_text)
        self.extra.set_visible(self.active)
        self.extra.set_sensitive(not self.busy)
        self.primary.set_sensitive(not (self.initial or self.busy))
        if self.busy:
            loading = row(9)
            loading.set_halign(Gtk.Align.CENTER)
            loading.append(Gtk.Spinner(spinning=True))
            status = label(self.busy, "progress")
            status.set_max_width_chars(20 if self.active else 38)
            status.set_ellipsize(Pango.EllipsizeMode.END)
            loading.append(status)
            self.primary.set_child(loading)
        else:
            self.primary.set_child(button_content(*action))
        problem = self.error or self.scan_error
        self.alert.set_text(problem)
        self.alert.set_visible(bool(problem))

    def refresh(self):
        if not (self.closing or self.busy or self.polling):
            self.polling = True
            self.submit(self.inspect, True)
        return GLib.SOURCE_CONTINUE

    def inspect(self):
        links = self.share.levels() if self.share.process else {}
        powered, devices = discover()
        return powered, devices, links

    def submit(self, task, polling=False):
        # All PipeWire and BlueZ work is serialized off the GTK event loop.
        job = self.pool.submit(task)
        job.add_done_callback(lambda done: GLib.idle_add(self.finish, done, polling))

    def finish(self, job, polling):
        if self.closing:
            return
        before = self.view_state()
        if polling:
            self.polling = False
            if self.busy:
                return
        else:
            self.busy = ""
        self.initial = False
        try:
            result = job.result()
            if polling:
                self.powered, self.devices, self.links = result
                self.scan_error = ""
                if self.share.process:
                    current = {h.address: h for h in self.devices}
                    self.pair = [current.get(h.address, h) for h in self.pair]
                else:
                    self.pair = choose_pair(self.devices, self.pair)
            else:
                self.links = result or {}
        except Exception as error:
            if isinstance(error, AudioError):
                message = str(error)
            else:
                traceback.print_exc()
                message = "Couldn’t check audio. Make sure Bluetooth and PipeWire are running."
            if polling and self.active == bool(self.share.process):
                self.scan_error = message
            else:
                self.error = message
        self.active = bool(self.share.process)
        if not polling or before != self.view_state():
            self.render()
        if self.start_requested:
            self.start_requested = False
            if self.powered and len(self.devices) == 2 and not self.scan_error:
                self.start()
        if not polling:
            self.refresh()

    def view_state(self):
        return (self.initial, self.devices, self.pair, self.powered, self.active,
                self.links, self.scan_error, self.error)

    def status(self, text):
        def show():
            if self.busy and not self.closing:
                self.busy = text
                self.render()
        GLib.idle_add(show)

    def start(self):
        pair = tuple(self.pair)

        def connect():
            outputs = connect_outputs(pair, self.cancel, self.status)
            if self.cancel.is_cancelled():
                return
            self.status("Linking audio…")
            if not self.share.process:
                self.share.start(outputs)
            elif self.share.outputs != outputs:
                raise AudioError("The audio profile changed. Stop sharing, then start again.")
            deadline = time.monotonic() + 4
            while len(links := self.share.levels()) != 2:
                if time.monotonic() >= deadline:
                    raise AudioError("Couldn’t restore both links. Stop sharing and try again.")
                time.sleep(.15)
            return links

        self.perform("Connecting…", connect)

    def change_level(self, address, change):
        def finish(job):
            if self.closing or self.busy:
                return
            try:
                self.links = job.result()
                self.error = ""
            except AudioError as error:
                self.error = str(error)
            self.render()

        job = self.pool.submit(self.share.adjust, address, change)
        job.add_done_callback(lambda done: GLib.idle_add(finish, done))

    def perform(self, text, task):
        self.busy, self.error = text, ""
        self.render()
        self.submit(task)

    def main_action(self, button):
        if self.active:
            self.perform("Stopping…", self.share.stop)
        elif not self.powered or self.scan_error or None in self.pair:
            self.settings()
        else:
            self.start()

    def secondary_action(self, button):
        if len(self.links) == 2:
            def test():
                self.share.chime()
                return self.share.levels()
            self.perform("Playing chime…", test)
        else:
            self.start()

    def shutdown(self):
        self.closing = True
        GLib.source_remove(self.timer)
        self.cancel.cancel()
        try:
            self.pool.submit(self.share.stop).result()
        finally:
            self.pool.shutdown()


def main():
    app = Gtk.Application(application_id=APP_ID)
    app.add_main_option("share", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                        "Start sharing on launch when exactly two sets are paired", None)

    def activate(application):
        window = application.get_active_window()
        if not window:
            Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
            css = Gtk.CssProvider()
            css.load_from_path(str(ASSETS / "style.css"))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            window = DuetWindow(application)
            window.start_requested = "--share" in sys.argv[1:]
            application.connect("shutdown", lambda *_: window.shutdown())
        window.present()

    app.connect("activate", activate)
    for signum in (signal.SIGTERM, signal.SIGINT):
        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signum, lambda *_: app.quit())
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
