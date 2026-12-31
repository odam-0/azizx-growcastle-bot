import json
import os
import tempfile
import unittest

import settings
from error_reports import SetupError


class Settings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "config.json")

    def tearDown(self):
        self.dir.cleanup()

    def load(self, text, *argv):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))
        return settings.load(settings.command_line(argv), self.path)

    def problem(self, text):
        with self.assertRaises(SetupError) as c:
            self.load(text)
        return str(c.exception)

    def test_no_file_is_fine(self):
        self.assertEqual(settings.load(settings.command_line([]), self.path), {})

    def test_example_is_valid(self):
        example = os.path.join(settings.HERE, "config.example.json")
        self.assertEqual(len(settings.load(settings.command_line([]), example)["tap_points"]), 12)

    def test_command_line_wins(self):
        cfg = self.load({"instance_name": "A", "ldplayer_dir": "C:\\x"}, "--instance", "B")
        self.assertEqual((cfg["instance_name"], cfg["ldplayer_dir"]), ("B", "C:\\x"))

    def test_file_saved_by_notepad(self):
        self.assertEqual(self.load('\ufeff{"instance_name": "A"}'), {"instance_name": "A"})

    def test_single_backslash_is_explained(self):
        text = self.problem('{\n "ldplayer_dir": "C:\\LDPlayer"\n}')
        self.assertIn("line 2", text)
        self.assertIn("twice", text)

    def test_misspelled_setting(self):
        self.assertIn('"tap_point"', self.problem({"tap_point": []}))
        self.assertEqual(self.load({"_note": "mine"}), {"_note": "mine"})

    def test_wrong_points(self):
        self.assertIn("point 2", self.problem({"tap_points": [[1, 2], [1, 2, 3]]}))
        self.assertIn("outside", self.problem({"tap_points": [[1500, 300]]}))
        self.assertIn("list", self.problem({"tap_points": 5}))
        self.assertIn("two numbers", self.problem({"tap_points": [[True, 1]]}))

    def test_smith(self):
        self.assertIn("1 to 99", self.problem({"smith_below_percent": 0}))
        self.assertIn("1 to 99", self.problem({"smith_below_percent": "45"}))
        self.assertIn("smith_point", self.problem({"smith_point": [440]}))
        self.assertEqual(self.load({"smith_below_percent": 60}), {"smith_below_percent": 60})

    def test_features(self):
        self.assertEqual(self.load({"features": {"chest": False}})["features"], {"chest": False})
        self.assertIn("unknown feature", self.problem({"features": {"chests": False}}))
        self.assertIn("without quotes", self.problem({"features": {"chest": "false"}}))
        self.assertIn("features", self.problem({"features": ["chest"]}))

    def test_folder_without_ldplayer(self):
        old, settings.LDPLAYER_CANDIDATES = settings.LDPLAYER_CANDIDATES, []
        try:
            with self.assertRaises(SetupError):
                settings.find_ldplayer(self.dir.name)
            open(os.path.join(self.dir.name, "ldconsole.exe"), "w").close()
            self.assertEqual(settings.find_ldplayer(self.dir.name), self.dir.name)
        finally:
            settings.LDPLAYER_CANDIDATES = old


if __name__ == "__main__":
    unittest.main()
