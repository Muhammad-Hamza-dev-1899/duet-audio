"""BlueZ pairing inventory and connections. Ubuntu Settings handles new pairs."""

import time
from dataclasses import dataclass

from gi.repository import Gio, GLib

from audio import AudioError, Graph

AUDIO_SINK = "0000110b-0000-1000-8000-00805f9b34fb"
LE_SINK = "0000184e-0000-1000-8000-00805f9b34fb"


@dataclass(frozen=True)
class Headphones:
    address: str
    name: str
    path: str
    connected: bool
    a2dp: bool


def inventory(objects):
    """Exclude keyboards, phones and other devices with no playback service."""
    paired = {}
    powered = {path for path, interfaces in objects.items()
               if interfaces.get("org.bluez.Adapter1", {}).get("Powered")}
    for path, interfaces in objects.items():
        props = interfaces.get("org.bluez.Device1", {})
        if not props.get("Paired") or props.get("Blocked"):
            continue
        services = {u.lower() for u in props.get("UUIDs", [])}
        if not ({AUDIO_SINK, LE_SINK} & services
                or props.get("Icon") in ("audio-headset", "audio-headphones", "audio-card")):
            continue
        address = props["Address"].upper()
        device = Headphones(address, props.get("Alias") or props.get("Name") or address,
                            path, props["Connected"], AUDIO_SINK in services)
        if address not in paired or device.connected or (
            props.get("Adapter") in powered and not paired[address].connected
        ):
            paired[address] = device
    return bool(powered), sorted(paired.values(), key=lambda h: (not h.connected, h.name.casefold(), h.address))


def discover():
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        objects, = bus.call_sync(
            "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects",
            None, GLib.VariantType.new("(a{oa{sa{sv}}})"), Gio.DBusCallFlags.NONE, 3500
        ).unpack()
    except GLib.Error as error:
        raise AudioError("Bluetooth is unavailable. Check Bluetooth in Ubuntu Settings.") from error
    return inventory(objects)


def connect_outputs(devices, cancel, progress):
    if len(devices) != 2 or len({h.address for h in devices}) != 2:
        raise AudioError("Select two different pairs of headphones.")
    for device in devices:
        if cancel.is_cancelled():
            raise AudioError("Connection cancelled.")
        if device.address in Graph.read().bluetooth():
            continue
        progress(f"Connecting to {device.name}…")
        # A device can already be connected for controls but lack an audio link.
        profile_only = device.connected and device.a2dp
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            bus.call_sync(
                "org.bluez", device.path, "org.bluez.Device1",
                "ConnectProfile" if profile_only else "Connect",
                GLib.Variant("(s)", (AUDIO_SINK,)) if profile_only else None,
                None, Gio.DBusCallFlags.NONE, 20000, cancel)
        except GLib.Error as error:
            remote = Gio.DBusError.get_remote_error(error)
            if remote not in ("org.bluez.Error.AlreadyConnected", "org.bluez.Error.InProgress"):
                if cancel.is_cancelled():
                    raise AudioError("Connection cancelled.") from error
                raise AudioError(f"Couldn’t connect to {device.name}. Turn it on and disconnect it "
                                 "from other devices, then try again.") from error

    progress("Waiting for both audio outputs…")
    deadline = time.monotonic() + 10
    while not cancel.is_cancelled():
        outputs = Graph.read().bluetooth()
        missing = [h.name for h in devices if h.address not in outputs]
        if not missing:
            return {h.address: outputs[h.address] for h in devices}
        if time.monotonic() >= deadline:
            raise AudioError(f"No playback output for {', '.join(missing)}. Check that both sets "
                             "stay connected and appear in Ubuntu Sound settings.")
        time.sleep(.3)
    raise AudioError("Connection cancelled.")
