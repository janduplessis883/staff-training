import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

import pyotp
import streamlit as st
from streamlit.testing.v1 import AppTest

from training_auth import authenticate


class LoginUITests(unittest.TestCase):
    def test_login_renders_installed_shadcn_otp(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"))
        app.secrets["app"] = {"PASSWORD": "test-password", "TOTP_SECRET": pyotp.random_base32()}
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual([field.label for field in app.text_input], ["Password"])
        self.assertEqual(len(app.get("bidi_component")), 1)
        self.assertNotIn("mfa_expires_at", app.session_state)

    def test_unconfigured_authentication_blocks_entry(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"))
        app.secrets["app"] = {"PASSWORD": "test-password", "TOTP_SECRET": ""}
        app.run()
        self.assertFalse(app.exception)
        self.assertIn("not configured", app.error[0].value)
        self.assertFalse(app.text_input)

    def test_login_and_logout(self):
        secret = pyotp.random_base32()
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"))
        app.secrets["app"] = {"PASSWORD": "test-password", "TOTP_SECRET": secret}
        with tempfile.TemporaryDirectory() as directory:
            verifier = partial(authenticate, db_path=Path(directory) / "auth.sqlite3")
            # Stop the protected page before calling external services.
            with patch("login_widgets.shadcn", None), patch("training_auth.authenticate", verifier), patch("training_ui.training_view_data", side_effect=st.stop):
                app.run()
                app.text_input[0].input("test-password")
                app.text_input[1].input("bad")
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertIn("Incorrect", app.error[0].value)
                self.assertNotIn("mfa_expires_at", app.session_state)
                self.assertEqual(app.text_input[1].value, "")
                self.assertEqual(app.session_state["mfa_attempt"], 1)
                app.text_input[0].input("test-password")
                app.text_input[1].input(pyotp.TOTP(secret).now())
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertIn("mfa_expires_at", app.session_state)
                next(button for button in app.button if button.label == "Sign out").click().run()
                self.assertFalse(app.exception)
                self.assertNotIn("mfa_expires_at", app.session_state)
                self.assertEqual(len(app.text_input), 2)


if __name__ == "__main__":
    unittest.main()
