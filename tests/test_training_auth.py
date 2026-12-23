import tempfile
import unittest
from pathlib import Path

import pyotp

from setup_totp import enrol
from training_auth import LOCK_SECONDS, MAX_FAILURES, authenticate, valid_secret


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "auth.sqlite3"
        self.secret = pyotp.random_base32()
        self.now = 1_800_000_000
        self.totp = pyotp.TOTP(self.secret)

    def code(self, offset=0):
        return self.totp.generate_otp(self.now // 30 + offset)

    def login(self, password, code, now=None):
        return authenticate(password, code, "password", self.secret, self.db,
                            now=self.now if now is None else now)

    def test_both_factors_required(self):
        self.assertEqual(self.login("wrong", self.code()), "invalid")
        self.assertEqual(self.login("password", ""), "invalid")
        self.assertEqual(self.login("password", "１２３４５６"), "invalid")
        self.assertEqual(self.login("password", self.code()), "ok")

    def test_replay_blocked_across_attempts(self):
        self.assertEqual(self.login("password", self.code()), "ok")
        self.assertEqual(self.login("password", self.code()), "invalid")
        self.assertEqual(self.login("password", self.code(1), self.now + 30), "ok")

    def test_expired_code_and_clock_drift(self):
        self.assertEqual(self.login("password", self.code(-2)), "invalid")
        self.assertEqual(self.login("password", self.code(-1)), "ok")

    def test_lockout_persists_across_sessions(self):
        for _ in range(MAX_FAILURES - 1):
            self.assertEqual(self.login("wrong", self.code()), "invalid")
        self.assertEqual(self.login("wrong", self.code()), "locked")
        self.assertEqual(self.login("password", self.code()), "locked")
        self.assertEqual(self.login("password", self.code(LOCK_SECONDS // 30),
                                    self.now + LOCK_SECONDS), "ok")

    def test_missing_or_invalid_secret_fails_closed(self):
        for secret in ("", "invalid", "A" * 33, None):
            self.assertFalse(valid_secret(secret))
            with self.assertRaises(ValueError):
                authenticate("password", self.code(), "password", secret, self.db)

    def test_enrolment_preserves_other_settings(self):
        import tomllib
        path = Path(self.temp.name) / "secrets.toml"
        path.write_text('[app]\nPASSWORD = "password"\n# preserve\nTOTP_SECRET = ""\n[other]\nkey = "unchanged"\n')
        secret = enrol(path)
        self.assertTrue(valid_secret(secret))
        config = tomllib.loads(path.read_text())
        self.assertEqual(config["app"]["TOTP_SECRET"], secret)
        self.assertEqual(config["app"]["PASSWORD"], "password")
        self.assertEqual(config["other"]["key"], "unchanged")
        self.assertIn("# preserve", path.read_text())
        with self.assertRaises(ValueError):
            enrol(path)
        self.assertEqual(enrol(path, show_existing=True), secret)

    def test_enrolment_adds_missing_setting(self):
        path = Path(self.temp.name) / "secrets.toml"
        path.write_text('[app]\nPASSWORD = "password"\n\n[other]\nkey = "unchanged"\n')
        self.assertTrue(valid_secret(enrol(path)))


if __name__ == "__main__":
    unittest.main()
