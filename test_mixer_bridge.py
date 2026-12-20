"""Exercise both ends of the USB protocol without real audio or serial ports."""
import io
from dataclasses import replace
from queue import SimpleQueue
import time
import unittest
from unittest.mock import Mock, patch

from channel_monitor import Channel, Output
from mixer_bridge import Bridge, SerialWorker, packet, wire_id

with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import mixer_demo as ui
    from mixer_pico import Link


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        ui.DEBUG = False
        self.writer = []
        self.link = Link(self.writer.append)
        self.link.poll = Mock()
        self.link.poll.poll.return_value = []
        self.link.last_send = -65
        self.mixer = ui.Mixer([], self.link)
        self.device = Channel("device", "Device", 40, False, True)
        self.app = Channel("chrome", "Chrome", 20, False, True)
        self.channels = {"device": self.device, "chrome": self.app}
        self.deliver(packet(self.channels))

    def deliver(self, text):
        for line in text.splitlines():
            self.link.receive(self.mixer, line, 0)

    def test_partial_list_and_protocol_noise(self):
        self.mixer.act("select", 1)
        self.deliver(">>>\nV|chrome|101|0\nV|chrome|42|2\nBEGIN|2\nCH|device|Device|9|0|1")
        self.assertEqual(self.mixer.channels[0][2], 40)
        self.deliver("END")
        self.assertEqual(self.writer, ["HELLO|1"])
        self.assertEqual(self.mixer.selected, "chrome")
        self.deliver("V|chrome|88|1")
        self.assertEqual(self.mixer.channels[1][2:], (88, True))
        self.assertFalse(self.link.pending)

    def test_fragmented_usb_and_disconnect(self):
        self.mixer.act("select", 1)
        for n, part in enumerate(["V|ch", "rome|51|0\r\n", "PING\n"], 1):
            source = io.StringIO(part)
            self.link.poll.poll.side_effect = lambda timeout: source.tell() < len(part)
            with patch("sys.stdin", source):
                self.link.service(self.mixer, n)
        self.assertEqual(self.mixer.channels[1][2], 51)
        self.assertEqual(self.writer, ["PONG"])
        self.link.service(self.mixer, 6600)
        self.assertFalse(self.mixer.channels)
        self.assertTrue(self.link.activity)
        self.assertEqual(self.writer[-1], "HELLO|1")
        self.link.service(self.mixer, 6601)
        self.deliver(packet(self.channels))
        self.assertTrue(self.link.activity)
        self.assertEqual(self.mixer.selected, "chrome")

    def test_only_real_volume_and_mute_changes_count_as_idle_activity(self):
        self.link.service(self.mixer, 1)
        self.deliver("PING\nV|device|40|0\nICON|chrome|" + "00" * 128)
        self.deliver(packet(self.channels))
        self.assertFalse(self.link.activity)
        self.deliver("V|chrome|65|0")
        self.assertTrue(self.link.activity)
        self.link.service(self.mixer, 2)
        self.deliver("V|chrome|65|1")
        self.assertTrue(self.link.activity)
        self.link.service(self.mixer, 3)
        self.deliver(packet(self.channels))
        self.assertTrue(self.link.activity)

    def test_coalesce_and_preserve_last_turn(self):
        self.mixer.act("volume")
        self.link.flush(0)
        for i in range(1, 11):
            self.mixer.act("volume")
            self.link.flush(i)
        self.deliver("V|device|41|0\nACK|device|41|0|SET|1")
        self.assertEqual(self.mixer.channels[0][2], 51)
        self.link.flush(65)
        self.assertEqual(self.writer, ["SET|device|41|1", "SET|device|51|2"])
        self.deliver("ACK|device|41|0|SET|1\nACK|device|50|0|SET|2")
        self.assertEqual(self.mixer.channels[0][2], 50)
        self.assertFalse(self.link.inflight)

    def test_ascii_and_id_stability(self):
        key = "name|with\ncontrol"
        ch = replace(self.app, key=key, name="\u00c4pp|hello\nworld")
        encoded = packet({"device": self.device, key: ch})
        self.assertTrue(encoded.isascii())
        self.deliver(encoded)
        self.assertEqual(self.mixer.channels[1][0], wire_id(key))
        self.assertLessEqual(len(self.mixer.channels[1][1]), 10)

    def test_no_echo_and_hidden_or_stale_commands(self):
        worker = SerialWorker()
        bridge = Bridge(worker)
        output = Mock(queue=SimpleQueue())
        bridge.attach(output)
        worker.connected = True
        worker.notify("HELLO|1")
        bridge.commands(self.channels)
        bridge.update(self.channels, 0)
        self.assertEqual(worker.outgoing.get()[1], packet(self.channels))
        self.assertEqual(worker.outgoing.get()[1], "PING")
        worker.notify("SET|chrome|71|12")
        worker.notify("SET|device|120|13")
        worker.notify("MUTE|system|1|14")
        worker.incoming.put((-1, "SET|device|0|0"))
        bridge.commands(self.channels)
        output.apply.assert_called_once_with("chrome", "SET", 71)
        self.channels["chrome"] = replace(self.app, volume=71)
        bridge.update(self.channels, .1)
        self.assertEqual(worker.outgoing.get()[1], "ACK|chrome|71|0|SET|12")
        self.assertTrue(worker.outgoing.empty())
        self.channels["chrome"] = replace(self.app, muted=True)
        bridge.update(self.channels, .2)
        self.assertEqual(worker.outgoing.get()[1], "V|chrome|20|1")

    def test_writes_all_group_members(self):
        output = Output(Mock())
        a, b, other = Mock(), Mock(), Mock()
        output.sessions = {"a": ("chrome", "", a), "b": ("chrome", "", b),
                           "c": ("other", "", other)}
        output.apply("chrome", "SET", 39)
        output.apply("chrome", "MUTE", 1)
        for app in (a, b):
            app.SimpleAudioVolume.SetMasterVolume.assert_called_once_with(.39, None)
            app.SimpleAudioVolume.SetMute.assert_called_once_with(1, None)
        other.SimpleAudioVolume.SetMute.assert_not_called()
        output.master.SetMute.assert_not_called()

    def test_worker_waits_for_greeting_and_drops_old_writes(self):
        worker = SerialWorker()
        usb = Mock(in_waiting=64)
        chunks = iter([b">>>\r\nHELLO|2\nSET|device|1|1\nHE", b"LLO|1\r\n",
                       b"debug\nSET|chrome|12|1\nPONG\n"])

        def read(size):
            data = next(chunks, None)
            if data is None:
                worker.stop.set()
                return b""
            if data.startswith(b"debug"):
                worker.outgoing.put((0, "stale"))
                worker.outgoing.put((1, "PING"))
            return data

        usb.read.side_effect = read
        worker.exchange(usb)
        self.assertEqual(worker.incoming.get_nowait(), (1, "HELLO|1"))
        self.assertEqual(worker.incoming.get_nowait(), (1, "SET|chrome|12|1"))
        self.assertTrue(worker.incoming.empty())
        usb.write.assert_called_once_with(b"PING\n")
