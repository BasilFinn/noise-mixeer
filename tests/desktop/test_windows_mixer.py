import unittest
from unittest.mock import Mock, patch

from examples.master_volume.windows_mixer import handle, read_state, synchronize


class MixerTests(unittest.TestCase):
    def setUp(self):
        self.audio = Mock()
        self.audio.GetMasterVolumeLevelScalar.return_value = 0.4000002
        self.audio.GetMute.return_value = 0

    def test_steps_use_windows_level_and_clamp(self):
        for delta, expected in [(1, .41), (-3, .37), (80, 1), (-60, 0)]:
            handle(self.audio, "MIX STEP %d" % delta)
            self.audio.SetMasterVolumeLevelScalar.assert_called_with(expected, None)
        self.audio.SetMute.assert_not_called()

    def test_press_preserves_level(self):
        for mute in (0, 1):
            self.audio.GetMute.return_value = mute
            self.assertEqual(read_state(self.audio), (40, bool(mute)))
            handle(self.audio, "MIX TOGGLE")
            self.audio.SetMute.assert_called_with(not mute, None)
        self.audio.SetMasterVolumeLevelScalar.assert_not_called()

    def test_ignore_debug_and_invalid_steps(self):
        for line in ("EPD partial (50, False)", "MIX STEP invalid", "MIX READY"):
            handle(self.audio, line)
        self.audio.SetMasterVolumeLevelScalar.assert_not_called()
        self.audio.SetMute.assert_not_called()

    def test_ram_launcher_bundles_shared_driver_and_master_example(self):
        port = Mock()
        port.exec_raw_no_follow.side_effect = KeyboardInterrupt
        with patch("builtins.print"), self.assertRaises(KeyboardInterrupt):
            synchronize(port, Mock(EndpointVolume=self.audio))
        source = port.exec_raw_no_follow.call_args.args[0]
        self.assertIn("class EPD(", source)
        self.assertIn("MIX READY", source)
        compile(source, "master_volume", "exec")
