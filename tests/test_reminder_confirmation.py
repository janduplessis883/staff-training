import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest


class ReminderConfirmationTests(unittest.TestCase):
    @patch("training_data.load_training")
    @patch("training_reminders.send_reminder", return_value=(True, "Sent"))
    def test_confirmation_is_specific_to_one_batch_and_consumed_on_send(self, send, load):
        staff = pd.DataFrame([
            {"Name": name, "Email": f"{name}@example.org", "notion_page_id": name, "training_cat": "admin"}
            for name in ("Alex", "Blair")
        ])
        courses = pd.DataFrame([{"course_name": "First aid", "departments": "admin",
                                 "frequency": 1, "notion_page_id": "course"}])
        load.return_value = staff, courses, pd.DataFrame()
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app_pages/reminders.py"))
        app.secrets["app"] = {"NOTION_TOKEN": "test", "NOTION_DATA_SOURCE_ID": "test", "RESEND_API_KEY": "test"}
        app.run()
        app.multiselect[1].set_value(["Alex"]).run()

        def send_button():
            self.assertFalse(app.exception)
            return next(b for b in app.button if b.label == "Send reminders")

        def confirm():
            app.checkbox[1].check().run()
            self.assertFalse(send_button().disabled)

        confirm()
        app.toggle[0].set_value(False).run()
        self.assertTrue(send_button().disabled)
        confirm()
        app.multiselect[1].set_value(["Blair"]).run()
        self.assertTrue(send_button().disabled)
        confirm()
        app.text_area[0].set_value("Please review").run()
        self.assertTrue(send_button().disabled)
        confirm()
        courses.loc[0, "course_name"] = "Updated course"
        app.run()
        self.assertTrue(send_button().disabled)
        confirm()
        staff.loc[1, "Email"] = "updated@example.org"
        app.run()
        self.assertTrue(send_button().disabled)
        send.assert_not_called()

        confirm()
        send_button().click().run()
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "updated@example.org")
        self.assertTrue(send_button().disabled)
        self.assertFalse(app.checkbox[1].value)
        self.assertEqual(app.dataframe[-1].value.iloc[0]["Result"], "Sent")
