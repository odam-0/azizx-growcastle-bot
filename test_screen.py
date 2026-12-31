"""What the bot sees on a screenshot and where it taps. Screens are drawn here, no emulator is needed."""
import unittest
from unittest import mock

from PIL import Image, ImageDraw

import growcastle_bot as bot

GRASS = (60, 90, 40)
CHEST = (210, 100, 140)
TEAL = (40, 120, 140)


class Screen(unittest.TestCase):
    size = (1280, 720)

    def setUp(self):
        bot.scale_to(*self.size)
        self.img = Image.new("RGB", self.size, GRASS)
        self.draw = ImageDraw.Draw(self.img)
        self.taps = []
        for name, value in (("get_screenshot_image", lambda: self.img), ("tap", lambda x, y: self.taps.append((x, y)))):
            p = mock.patch.object(bot, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(bot.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def box(self, point, color, r=6):
        x, y = point
        self.draw.rectangle((x - r, y - r, x + r, y + r), fill=color)

    def test_battle_is_the_white_wave_bar(self):
        self.assertFalse(bot.in_battle())
        self.box(bot.WAVE_BAR_PIXEL, (255, 255, 255))
        self.assertTrue(bot.in_battle())
        self.assertTrue(bot.ensure_battle())
        self.assertEqual(self.taps, [])

    def test_exit_question_gets_continue(self):
        self.assertFalse(bot.handle_exit_confirm_if_present())
        self.box(bot.EXIT_BTN_PIXEL, bot.EXIT_BTN_COLOR)
        self.assertTrue(bot.handle_exit_confirm_if_present())
        self.assertEqual(self.taps, [bot.CONTINUE_BTN])

    def test_never_taps_gold_in_place_of_battle(self):
        self.box(bot.BATTLE_BUTTON, (235, 170, 23))
        self.assertFalse(bot.ensure_battle())
        self.assertNotIn(bot.BATTLE_BUTTON, self.taps)
        self.assertEqual(set(self.taps), set(bot.CLOSE_BUTTONS))

    def test_taps_battle_button(self):
        self.box(bot.BATTLE_BUTTON, (90, 60, 40))
        bot.ensure_battle()
        self.assertIn(bot.BATTLE_BUTTON, self.taps)

    def test_chest_is_a_cluster_of_pink(self):
        self.draw.rectangle((840, 420, 842, 422), fill=CHEST)
        self.assertIsNone(bot.find_mimic_chest())  # a stray spot
        self.draw.rectangle((610, 310, 645, 340), fill=CHEST)
        x, y = bot.find_mimic_chest()
        self.assertTrue(610 <= x <= 645 and 310 <= y <= 340, (x, y))

    def test_pink_in_the_top_bar_is_not_a_chest(self):
        self.draw.rectangle((600, 0, 660, 38), fill=CHEST)
        self.assertIsNone(bot.find_mimic_chest())

    def test_diamonds_at_max(self):
        self.assertFalse(bot.is_diamond_maxed())
        x0, y0, _, _ = bot.DIAMOND_MAX_REGION
        self.draw.rectangle((x0 + 10, y0 + 10, x0 + 30, y0 + 20), fill=TEAL)
        self.assertTrue(bot.is_diamond_maxed())

    def test_no_upgrade_taps_when_the_card_is_closed(self):
        x0, y0, _, _ = bot.DIAMOND_MAX_REGION
        self.draw.rectangle((x0 + 10, y0 + 10, x0 + 30, y0 + 20), fill=TEAL)
        bot.maybe_spend_diamonds()
        self.assertNotIn(bot.LV_UP_BUTTON, self.taps)
        self.box(bot.LV_UP_BUTTON, bot.LV_UP_OPEN_COLOR)
        bot.maybe_spend_diamonds()
        self.assertEqual(self.taps.count(bot.LV_UP_BUTTON), bot.DIAMOND_MAX_UPGRADE_TAPS)
        self.assertEqual(self.taps[-2:], [bot.HERO_CARD_CLOSE, bot.HEROES_PANEL_CLOSE])

    def test_diamonds_go_to_the_hero_from_the_config(self):
        kept = (bot.DIAMOND_HERO_BASE, bot.DIAMOND_HERO_NAME)
        with mock.patch.object(bot.settings, "find_ldplayer", return_value="C:\\LDPlayer"):
            bot.use_settings({"diamond_hero_point": [292, 180], "diamond_hero_name": "Slinger"})
        try:
            bot.scale_to(*self.size)
            x0, y0, _, _ = bot.DIAMOND_MAX_REGION
            self.draw.rectangle((x0 + 10, y0 + 10, x0 + 30, y0 + 20), fill=TEAL)
            bot.maybe_spend_diamonds()
            self.assertEqual(set(self.taps), {(round(292 * self.size[0] / 1280), round(180 * self.size[1] / 720))})
        finally:
            bot.DIAMOND_HERO_BASE, bot.DIAMOND_HERO_NAME = kept

    def test_diamond_game_can_be_switched_off(self):
        for cup in bot.DIAMOND_CUPS:
            self.box(cup, bot.CUP_COLOR)
        with mock.patch.dict(bot.FEATURES, diamond_game=False):
            bot.ensure_battle()
        self.assertNotIn(bot.DIAMOND_START_BTN, self.taps)

    def test_diamond_game_needs_three_cups(self):
        self.box(bot.DIAMOND_CUPS[0], bot.CUP_COLOR)
        self.box(bot.DIAMOND_CUPS[2], bot.CUP_COLOR)
        self.assertFalse(bot.looks_like_diamond_game())
        self.box(bot.DIAMOND_CUPS[4], bot.CUP_COLOR)
        self.assertTrue(bot.looks_like_diamond_game())


class BigScreen(Screen):
    size = (1600, 900)

    def test_points_are_scaled(self):
        self.assertEqual(bot.TAP_POINTS[0], (565, 455))
        self.assertEqual(bot.BATTLE_BUTTON, (1500, 788))


class Digits(unittest.TestCase):
    def test_every_template_reads_as_its_own_digit(self):
        w, h = bot.DIGIT_NORM_SIZE
        for digit, templates in bot.DIGIT_TEMPLATES.items():
            for bits in templates:
                img = Image.new("L", (w, h), 128)
                # ink is the white core or the black outline of a digit
                img.putdata([(255 if i % 2 else 0) if bit else 128 for i, bit in enumerate(bits)])
                self.assertEqual(bot._classify_digit(bot._norm_slice_bits(img, 0, w)), (digit, 0))

    def test_no_guess_at_other_resolutions(self):
        bot.scale_to(1280, 720)
        self.assertIsNone(bot.read_stat_number(bot.HP_REGION))


class Smith(unittest.TestCase):
    def play(self, *hp):
        """Feeds these HP readings to the bot and returns how often Smith was used."""
        bot._hp_running_max, bot._hp_pending_max, bot._low_hp_streak = 0, None, 0
        bot.scale_to(1600, 900)
        with mock.patch.object(bot, "read_stat_number", side_effect=hp), mock.patch.object(bot, "tap") as tap:
            for _ in hp:
                bot.maybe_use_smith()
        return tap.call_count

    def test_two_low_readings_in_a_row(self):
        self.assertEqual(self.play(900000, 900000, 300000, 300000), 1)
        self.assertEqual(self.play(900000, 900000, 300000, 800000, 300000), 0)

    def test_one_wrong_high_reading_does_not_become_the_maximum(self):
        self.assertEqual(self.play(500000, 500000, 990000, 400000, 400000), 0)

    def test_limit_from_the_config(self):
        with mock.patch.object(bot, "HP_LOW_THRESHOLD_PCT", 70):
            self.assertEqual(self.play(900000, 900000, 600000, 600000), 1)
        self.assertEqual(self.play(900000, 900000, 600000, 600000), 0)

    def test_unreadable_frames_are_skipped(self):
        self.assertEqual(self.play(None, 900000, None, 900000, 300000, None, 300000), 1)


if __name__ == "__main__":
    unittest.main()
