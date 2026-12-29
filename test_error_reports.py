import getpass
import json
import os
import tempfile
import unittest

import error_reports as er


def fail(text):
    try:
        raise ValueError(text)
    except ValueError as e:
        return e


class ErrorReports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        er.CHOICE_PATH = os.path.join(self.dir.name, "reports.txt")
        er._seen.clear()
        self.sent = []
        er._post = self.sent.append

    def tearDown(self):
        self.dir.cleanup()

    def test_nothing_without_a_yes(self):
        er.report(fail("x"), "1.1.0", crash=True)
        er.allow(False)
        er.report(fail("x"), "1.1.0", crash=True)
        self.assertEqual(self.sent, [])

    def test_nothing_personal(self):
        er.allow(True)
        er.report(fail(f"C:\\Users\\Olimjon Karimov\\a.txt: {getpass.getuser()} 'Acc 2' me@mail.com 192.168.1.5"), "1.1.0", crash=True)
        text = json.dumps(self.sent)
        for word in ("Olimjon", "Karimov", "Acc 2", "mail.com", "192.168", os.path.dirname(os.path.abspath(__file__)).replace("\\", "\\\\")):
            self.assertNotIn(word, text)
        self.assertIn("at fail (test_error_reports.py:", text)

    def test_same_error_once_and_at_most_five(self):
        er.allow(True)
        for i in [0, 0, 0] + list(range(20)):
            er.report(fail(f"number {i}"), "1.1.0", crash=True)
        self.assertEqual(len(self.sent), er.MOST)

    def test_setup_mistakes_are_not_reported(self):
        er.allow(True)
        er.report(er.SetupError("ADB is off"), "1.1.0", crash=True)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
