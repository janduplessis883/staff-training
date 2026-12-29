import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pyotp
from streamlit.testing.v1 import AppTest


def training_app():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"))
    app.secrets["app"] = {
        "PASSWORD": "test", "TOTP_SECRET": pyotp.random_base32(),
        "NOTION_TOKEN": "test", "NOTION_DATA_SOURCE_ID": "test",
    }
    app.session_state["mfa_expires_at"] = time.monotonic() + 300
    return app


class CategoryGapTests(unittest.TestCase):
    def test_all_clear_requires_complete_coverage(self):
        staff = pd.DataFrame([
            {"Name": "Alex", "training_cat": "admin", "notion_page_id": "s1"},
            {"Name": "Pat", "training_cat": "typo", "notion_page_id": "s2"},
        ])
        courses = pd.DataFrame([{
            "course_name": "Fire", "departments": "Admin", "frequency": 0, "notion_page_id": "c1",
        }])
        records = pd.DataFrame([{
            "staff_relation": ["s1"], "course_relation": ["c1"], "completion_date": "2020-01-01",
        }])
        with patch("training_ui.load_training") as views, patch("training_data.load_training") as reminders:
            views.return_value = reminders.return_value = staff, courses, records
            app = training_app().run()
            for page in ("training_list", "training_matrix", "reminders"):
                app.switch_page(f"app_pages/{page}.py").run()
                self.assertFalse(app.exception)
                self.assertIn("Pat — typo", [entry.value for entry in app.text])
                self.assertFalse(app.success)
            reminders.return_value = staff, courses.iloc[:0], records
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.warning)
            self.assertFalse(app.success)
            reminders.return_value = staff.iloc[:1], courses, records
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.success)
