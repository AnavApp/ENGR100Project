import tempfile
import unittest
from pathlib import Path

from config import DEFAULT_PATH, PROJECT_DIR, ConfigError, load_config
from rover_types import PathColor


def write_variant(text: str) -> Path:
    tmp = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False)
    tmp.write(text)
    tmp.close()
    return Path(tmp.name)


class ConfigTests(unittest.TestCase):
    base = DEFAULT_PATH.read_text()

    def load_with(self, old: str, new: str):
        self.assertIn(old, self.base, "test needs updating: text not in rover.toml")
        path = write_variant(self.base.replace(old, new, 1))
        try:
            return load_config(path)
        finally:
            path.unlink()

    def test_real_file_loads(self):
        cfg = load_config()
        self.assertEqual(cfg.network.down_stream_url(), "http://192.168.50.227/stream")
        self.assertEqual(cfg.network.command_port, 5005)
        self.assertEqual(set(cfg.colors), set(PathColor))
        self.assertEqual(len(cfg.colors[PathColor.RED].ranges), 2)  # hue wraps
        self.assertIsInstance(cfg.control.kp, float)
        self.assertEqual(cfg.logging.log_dir, PROJECT_DIR / "logs")

    def test_missing_file(self):
        with self.assertRaisesRegex(ConfigError, "not found"):
            load_config("/nonexistent/rover.toml")

    def test_typo_key_rejected(self):
        with self.assertRaisesRegex(ConfigError, "unknown key.*kpp"):
            self.load_with("kp = 0.75", "kpp = 0.75")

    def test_missing_key_rejected(self):
        with self.assertRaisesRegex(ConfigError, "missing key control.kp"):
            self.load_with("kp = 0.75", "")

    def test_missing_color(self):
        with self.assertRaisesRegex(ConfigError, "colors.blue"):
            self.load_with("[colors.blue]", "[colors.purple]")

    def test_hue_out_of_range(self):
        with self.assertRaisesRegex(ConfigError, "H must be 0-179"):
            self.load_with("high = [179, 255, 255] } ]   # calibrate",
                           "high = [180, 255, 255] } ]   # calibrate")

    def test_low_above_high(self):
        with self.assertRaisesRegex(ConfigError, "low value"):
            self.load_with("low = [40, 80, 50],   high = [85, 255, 255]",
                           "low = [90, 80, 50],   high = [85, 255, 255]")

    def test_hysteresis_required(self):
        with self.assertRaisesRegex(ConfigError, "clear_cm"):
            self.load_with("clear_cm = 20", "clear_cm = 10")

    def test_cameras_must_differ(self):
        with self.assertRaisesRegex(ConfigError, "must differ"):
            self.load_with('front_cam_ip = "192.168.50.228"', 'front_cam_ip = "192.168.50.227"')

    def test_wrong_type(self):
        with self.assertRaisesRegex(ConfigError, "whole number"):
            self.load_with("command_port = 5005", 'command_port = "5005"')

    def test_speed_order(self):
        with self.assertRaisesRegex(ConfigError, "min_speed"):
            self.load_with("min_speed = 60", "min_speed = 120")


if __name__ == "__main__":
    unittest.main()
