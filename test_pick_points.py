import json
import os
import tempfile
import tkinter
import unittest

from PIL import Image

import pick_points


class PickPoints(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tkinter.Tk()
        except tkinter.TclError as e:
            self.skipTest(f"no screen: {e}")
        self.root.withdraw()  # the window is never shown
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "config.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"instance_name": "Acc 2", "tap_points": [[1, 2]], "features": {"chest": False}}, f)
        self.pictures = 0
        self.picker = pick_points.Picker(self.root, self.take, [(1, 2)], self.path)

    def tearDown(self):
        try:
            self.root.destroy()
        except tkinter.TclError:
            pass  # already closed by Save
        self.dir.cleanup()

    def take(self):
        self.pictures += 1
        return Image.new("RGB", (1600, 900), (60, 90, 40))

    def test_save_keeps_order_and_other_settings(self):
        for p in ((452, 364), (10, 10), (372, 188)):
            self.picker.add(*p)
        self.picker.undo()
        self.picker.add(292, 180)
        self.picker.finish()
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(json.loads(text), {
            "instance_name": "Acc 2", "tap_points": [[452, 364], [10, 10], [292, 180]], "features": {"chest": False}})
        self.assertIn("    [452, 364],\n", text)
        self.assertTrue(self.picker.saved)

    def test_nothing_is_saved_without_points(self):
        self.picker.add(5000, 10)  # outside
        self.picker.finish()
        self.assertFalse(self.picker.saved)
        self.assertEqual(str(self.picker.save_button["state"]), "disabled")

    def test_new_picture_keeps_the_points(self):
        self.picker.add(100, 100)
        self.picker.refresh()
        self.assertEqual((self.pictures, self.picker.points), (2, [(100, 100)]))


if __name__ == "__main__":
    unittest.main()
