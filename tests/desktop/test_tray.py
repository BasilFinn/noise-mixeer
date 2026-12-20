"""Tests use temporary config files and a mocked per-user Run key."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from channel_monitor import Channel, Filters
from mixer_bridge import single_instance
import mixer_tray as tray


class TrayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "channels.json"

    def test_hidden_order_and_whitelist(self):
        data = {"hidden": ["System", "Chrome.exe"], "whitelist": ["VLC"], "order": ["VLC"]}
        tray.write_config(data, self.path)
        shown = tray.toggle_channel("chrome", self.path)
        self.assertEqual(shown.hidden, {"system"})
        self.assertEqual(shown.allow, {"chrome", "vlc"})
        hidden = tray.toggle_channel("chrome", self.path)
        self.assertIn("chrome", hidden.hidden)
        self.assertEqual(hidden.order, ("vlc",))
        self.assertTrue(tray.toggle_channel("only_active", self.path).active)
        before = self.path.read_bytes()
        tray.toggle_channel("device", self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(json.loads(before)["only_active"])

    def test_bad_config_is_not_replaced(self):
        self.path.write_text("{broken")
        with self.assertRaises(ValueError):
            tray.toggle_channel("chrome", self.path)
        self.assertEqual(self.path.read_text(), "{broken")

    def test_menu_includes_inactive_hidden_and_closed_apps(self):
        with patch.object(tray, "TrayIcon"):
            app = tray.MixerTray()
        channels = {"device": Channel("device", "Device", 70, False, True),
                    "system": Channel("system", "System sounds", 30, False, False),
                    "chrome": Channel("chrome", "Chrome", 60, False, True)}
        app.observe(channels, Filters({}))
        del channels["chrome"]
        app.observe(channels, Filters({}))
        device, system, chrome = list(app.channel_items())[:3]
        self.assertTrue(device.checked)
        self.assertFalse(device.enabled)
        self.assertFalse(system.checked)
        self.assertTrue(chrome.checked)
        self.assertIn("closed", chrome.text)
        with patch.object(app, "change") as change:
            system(app.icon)
            change.assert_called_once_with("system")
            chrome(app.icon)
            change.assert_called_with("chrome")

    def test_toggle_startup_only_uses_our_value(self):
        with patch.object(tray, "winreg") as registry:
            registry.QueryValueEx.side_effect = FileNotFoundError()
            tray.toggle_startup()
            key = registry.CreateKeyEx.return_value.__enter__.return_value
            registry.SetValueEx.assert_called_once_with(
                key, tray.RUN_NAME, 0, registry.REG_SZ, tray.launch_command())
            registry.QueryValueEx.side_effect = None
            registry.QueryValueEx.return_value = (tray.launch_command(), registry.REG_SZ)
            tray.toggle_startup()
            registry.DeleteValue.assert_called_once_with(key, tray.RUN_NAME)

    def test_existing_mutex_rejects_another_owner(self):
        with single_instance():
            with single_instance() as second:
                self.assertFalse(second)

    def test_keyboard_free_reconnect_and_quit(self):
        with patch.object(tray, "TrayIcon") as icon:
            app = tray.MixerTray()
        self.assertEqual(icon.call_args.args[0], "NoiseMixeer")
        self.assertEqual(icon.call_args.args[2], "Noise Mixeer")
        menu = icon.call_args.args[3]
        items = list(menu.items)
        items[1](app.icon)
        self.assertTrue(app.worker.reconnect.is_set())
        items[-1](app.icon)
        self.assertTrue(app.worker.stop.is_set())
        app.icon.stop.assert_called_once()
