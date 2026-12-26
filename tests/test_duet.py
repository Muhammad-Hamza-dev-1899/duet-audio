import unittest
from unittest.mock import MagicMock, patch

from gi.repository import Gio

from audio import AudioError, Graph, module_options
from duet import choose_pair
from headphones import AUDIO_SINK, Headphones, inventory, connect_outputs


def example(address, connected=False):
    return Headphones(address, "My headphones", "/device" + address[:2], connected, True)


a = example("AA:BB:CC:DD:EE:FF")
b = example("11:22:33:44:55:66", True)
c = example("77:88:99:00:11:22")
first = "bluez_output.AA_BB_CC_DD_EE_FF.1"
second = "bluez_output.11_22_33_44_55_66"


class Tests(unittest.TestCase):
    def test_only_available_paired_audio(self):
        def entry(address, **custom):
            return {"org.bluez.Device1": {"Address": address, "Connected": False, "Paired": True,
                    "Alias": "My headphones", "UUIDs": [AUDIO_SINK], **custom}}
        powered, devices = inventory({
            "/controller": {"org.bluez.Adapter1": {"Powered": True}},
            a.path: entry(a.address), b.path: entry(b.address, Connected=True),
            "/other": entry(c.address, Blocked=True),
            "/keyboard": entry("input", UUIDs=[], Icon="input-keyboard"),
            "/nearby": entry("unpaired", Paired=False),
        })
        self.assertTrue(powered)
        self.assertEqual(devices, [b, a])

    def test_keep_selections_by_address(self):
        newer = example(a.address, True)
        self.assertEqual(choose_pair([b, newer, c], [a, None]), [newer, b])
        self.assertEqual(choose_pair([b, c], [a, b]), [c, b])
        self.assertEqual(choose_pair([], [a, b]), [None, None])

    def test_public_bluetooth_outputs_only(self):
        def sink(name, **custom):
            return {"media.class": "Audio/Sink", "node.name": name, **custom}
        graph = Graph({
            1: sink("alsa_output.speakers"), 2: sink(first), 3: sink(second),
            4: sink("bluez_output.77_88_99_00_11_22.0", **{"api.bluez5.internal": True}),
            5: sink("bluez_output_internal.11_22_33_44_55_66.1"),
            6: {"media.class": "Audio/Source", "node.name": first},
        }, set(), None, None)
        self.assertEqual(graph.bluetooth(), {a.address: first, b.address: second})

    def test_only_two_distinct_exact_sinks(self):
        for invalid in ([first], [first, first], [first, "alsa_output.speakers"],
                        [first, 'bluez_output.foo" } { node.name = "~.*']):
            with self.assertRaises(AudioError):
                module_options(invalid)
        options = module_options([first, second])
        self.assertIn(first, options)
        self.assertIn(second, options)
        self.assertIn("combine.latency-compensate = true", options)

    @patch("headphones.Gio.bus_get_sync")
    @patch("headphones.Graph.read")
    def test_only_connect_missing_device_and_exclude_third(self, read, bus):
        missing = MagicMock()
        missing.bluetooth.return_value = {b.address: second}
        ready = MagicMock()
        ready.bluetooth.return_value = {a.address: first, b.address: second, c.address: "unselected"}
        read.side_effect = [missing, ready, ready]
        selected = connect_outputs([a, b], Gio.Cancellable(), lambda *_: None)
        self.assertEqual(selected, {a.address: first, b.address: second})
        call = bus.return_value.call_sync
        call.assert_called_once()
        self.assertEqual(call.call_args.args[1:4], (a.path, "org.bluez.Device1", "Connect"))

    def test_cancel_before_connect(self):
        cancel = Gio.Cancellable()
        cancel.cancel()
        with self.assertRaisesRegex(AudioError, "cancelled"):
            connect_outputs([a, b], cancel, lambda *_: None)

    def test_duplicate_addresses_are_rejected(self):
        with self.assertRaises(AudioError):
            connect_outputs([a, example(a.address, True)], Gio.Cancellable(), lambda *_: None)
