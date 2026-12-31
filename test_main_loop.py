"""The whole loop against a drawn battle screen, without an emulator."""
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

import growcastle_bot as bot


class MainLoop(unittest.TestCase):
    def play(self, cycles, **features):
        """Runs main() for this many cycles and returns the taps and the text of the log."""
        taps = []
        img = Image.new("RGB", (1280, 720), (60, 90, 40))
        draw = ImageDraw.Draw(img)
        draw.rectangle((690, 50, 710, 60), fill=(255, 255, 255))  # battle is running
        draw.rectangle((610, 310, 645, 340), fill=(210, 100, 140))  # a chest

        def tap(x, y):
            taps.append((x, y))
            if taps.count(bot.TAP_POINTS[-1]) > cycles:
                raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.multiple(bot, SCRIPT_DIR=folder, setup_device=lambda: bot.scale_to(1280, 720),
                                     launch_game=mock.DEFAULT, freeze_watcher=mock.DEFAULT, tap=tap,
                                     get_screenshot_image=lambda: img), \
                    mock.patch.object(bot.time, "sleep"), mock.patch.object(bot.log, "handlers", []), \
                    mock.patch.object(bot, "acquire_control_lock"), mock.patch.dict(bot.FEATURES, features):
                with self.assertRaises(SystemExit):
                    bot.main()
                for handler in bot.log.handlers:
                    handler.close()
            with open(os.path.join(folder, "growcastle_bot_LDPlayer.log"), encoding="utf-8") as f:
                return taps, f.read()

    def test_cycles(self):
        taps, log = self.play(3)
        heroes = [t for t in taps if t in bot.TAP_POINTS]
        self.assertEqual(heroes[:12], bot.TAP_POINTS)
        self.assertNotIn(bot.BATTLE_BUTTON, taps)
        self.assertIn("3 cycles, 4 chests", log)
        self.assertNotIn("Unexpected error", log)

    def test_feature_switched_off(self):
        _, log = self.play(2, chest=False)
        self.assertIn("Switched off in config.json: chest", log)
        self.assertNotIn("Bonus chest", log)


if __name__ == "__main__":
    unittest.main()
