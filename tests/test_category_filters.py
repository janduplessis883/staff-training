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


class CategoryFilterTests(unittest.TestCase):
    def test_filter_uses_individual_staff_course_matches(self):
        staff = pd.DataFrame([{"Name": "Pat", "training_cat": "Admin|Clinical", "notion_page_id": "s1"}])
        courses = pd.DataFrame([
            {"course_name": name, "departments": categories, "notion_page_id": name}
            for name, categories in [("Office", "Admin"), ("Care", "Clinical"), ("Fire", "Admin|Clinical")]
        ])
        with patch("training_ui.load_training", return_value=(staff, courses, pd.DataFrame())):
            app = training_app().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect[0].options, ["admin", "clinical"])
            app.multiselect[0].select("admin").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["Course"].tolist(), ["Fire", "Office"])
            app.multiselect[0].select("clinical").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["Course"].tolist(), ["Care", "Fire", "Office"])
            app.switch_page("app_pages/training_matrix.py").run()
            app.multiselect[0].set_value(["admin"]).run()
            self.assertFalse(app.exception)
            matrix = app.dataframe[0].value
            self.assertEqual(len(matrix), 1)
            self.assertEqual(list(matrix.columns), ["Staff", "Category", "Fire", "Office"])
