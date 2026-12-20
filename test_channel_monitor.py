import io
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from channel_monitor import Channel, Config, Console, Filters, Output, merge


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.volume = Channel("device", "Device", 40, False, True)
        self.chrome = Channel("chrome", "chrome", 55, True, False)
        self.music = Channel("spotify", "Spotify", 35, False, True)
        self.system = Channel("system", "System sounds", 50, False, False)
        self.channels = merge([self.volume, self.chrome, self.music, self.system])

    def test_case_insensitive_filters_and_pinning(self):
        self.assertEqual(list(Filters({}).visible(self.channels)), ["device", "chrome", "spotify"])
        filters = Filters({"hidden": ["device"], "order": ["Spotify.EXE", "device"]})
        self.assertEqual(list(filters.visible(self.channels)), ["device", "spotify", "chrome", "system"])
        filters = Filters({"whitelist": ["chrome.EXE", "Spotify"], "only_active": True})
        self.assertEqual(list(filters.visible(self.channels)), ["device", "spotify"])
        filters = Filters({"whitelist": []})
        self.assertEqual(list(filters.visible(self.channels)), ["device"])

    def test_merge_prefers_active_and_mute_requires_all(self):
        active = replace(self.chrome, volume=29, muted=False, active=True)
        result = merge([self.chrome, active])
        self.assertEqual(result, {"chrome": replace(active, sessions=2)})

    def test_reload_valid_invalid_and_repaired_config(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            path = Path(directory) / "channels.json"
            cfg = Config(path)
            for body, expected in [('{"hidden":["CHROME"]}', {"chrome"}),
                                   ('{"hidden":"wrong"}', {"chrome"}),
                                   ('{"hidden":[]}', set())]:
                path.write_text(body)
                cfg.stamp = None
                cfg.reload()
                self.assertEqual(cfg.filters.hidden, expected)

    def test_batched_list_and_immediate_volume(self):
        console = Console()
        out = io.StringIO()
        with redirect_stdout(out):
            console.update({"device": self.volume}, 0)
            console.update(self.channels, 1)
            changed = dict(self.channels, device=replace(self.volume, volume=70),
                           chrome=replace(self.chrome, active=True))
            console.update(changed, 2)
            console.update(changed, 2.5)
            self.assertEqual(out.getvalue().count("Changed"), 1)
            self.assertEqual(out.getvalue().count("Visible channels"), 1)
            console.update(changed, 3.3)
            console.update(changed, 5)
            self.assertEqual(out.getvalue().count("Visible channels"), 2)

    def test_lifecycle_uses_notifications_after_initial_enumeration(self):
        device = Mock(volume_percent=40)
        manager = device.AudioSessionManager
        manager.GetSessionEnumerator.return_value.GetCount.return_value = 0
        output = Output(device)
        output.start()
        session = Mock(InstanceIdentifier="instance", ProcessId=123, State=1)
        session.Process.name.return_value = "CHROME.EXE"
        session.SimpleAudioVolume.GetMasterVolume.return_value = 0.6
        session.SimpleAudioVolume.GetMute.return_value = 0
        output.created.on_session_created(session)
        output.wait(0)
        self.assertEqual(output.snapshot()["chrome"].volume, 60)
        session.State = 2
        self.assertNotIn("chrome", output.snapshot())
        session.unregister_notification.assert_called_once()
        manager.GetSessionEnumerator.assert_called_once()
        output.close()
        manager.UnregisterSessionNotification.assert_called_once_with(output.created)
