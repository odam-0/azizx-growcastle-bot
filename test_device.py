import logging
import os
import tempfile
import types
import unittest
from unittest import mock

import growcastle_bot as bot
from error_reports import SetupError
from session import Session


class Device(unittest.TestCase):
    def resolve(self, index, asked, devices, running="A\n"):
        """Runs _resolve_adb_serial against an LDPlayer that gives these answers."""
        def run(cmd, **_):
            if "get-serialno" in cmd:
                out = asked
            elif "runninglist" in cmd:
                out = running
            else:
                out = "List of devices attached\n" + "".join(f"{d}\n" for d in devices)
            return types.SimpleNamespace(stdout=out)
        with mock.patch.object(bot.subprocess, "run", run), mock.patch.object(bot.time, "sleep"):
            return bot._resolve_adb_serial(index)

    def test_two_instances_get_their_own_device(self):
        both = ["emulator-5554\tdevice", "emulator-5556\tdevice"]
        self.assertEqual(self.resolve(0, "emulator-5554\n", both, "A\nB\n"), "emulator-5554")
        self.assertEqual(self.resolve(1, "emulator-5556\n", both, "A\nB\n"), "emulator-5556")

    def test_usual_port_when_ldplayer_says_nothing(self):
        both = ["emulator-5554\tdevice", "127.0.0.1:5557\tdevice"]
        self.assertEqual(self.resolve(1, "", both, "A\nB\n"), "127.0.0.1:5557")

    def test_unusual_port_when_it_is_the_only_one(self):
        self.assertEqual(self.resolve(0, "unknown", ["127.0.0.1:21503\tdevice"]), "127.0.0.1:21503")

    def test_never_another_account(self):
        with self.assertRaises(SetupError):
            self.resolve(1, "", ["emulator-5554\tdevice", "emulator-5556\toffline"], "A\nB\n")

    def test_nothing_connected(self):
        with self.assertRaises(SetupError):
            self.resolve(0, "", [])


class Log(unittest.TestCase):
    def test_file_per_instance_with_the_details_of_errors(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(bot, "SCRIPT_DIR", folder), \
                mock.patch.object(bot, "INSTANCE_NAME", "Acc 2"), mock.patch.object(bot.log, "handlers", []):
            bot.log_to_file()
            bot.log.info("45% is fine")
            try:
                raise ValueError("broken frame")
            except ValueError:
                bot.log.debug("Details:", exc_info=True)
            logging.Handler.close(bot.log.handlers[0])
            bot.log.handlers[0].stream.close()
            with open(os.path.join(folder, "growcastle_bot_Acc_2.log"), encoding="utf-8") as f:
                text = f.read()
        self.assertIn("INFO 45% is fine", text)
        self.assertIn("ValueError: broken frame", text)


class SessionCounts(unittest.TestCase):
    def test_summary(self):
        s = Session()
        s.started -= 3 * 3600 + 5 * 60
        self.assertEqual(s.summary(), "3 h 5 min, 0 cycles")
        s.add("cycles")
        s.add("chests")
        s.add("chests")
        self.assertEqual(s.summary(), "3 h 5 min, 1 cycles, 2 chests")
        with self.assertRaises(ValueError):
            s.add("chest")


if __name__ == "__main__":
    unittest.main()
