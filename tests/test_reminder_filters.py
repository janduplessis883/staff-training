import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest


class ReminderFilterTests(unittest.TestCase):
    @patch("training_data.load_training")
    @patch("training_reminders.reminder_report")
    @patch("training_reminders.send_reminder", return_value=(True, "Sent"))
    def test_only_matching_people_and_courses_are_included(self, send, reminder_report, load):
        report = pd.DataFrame([
            ("a", "Alex", "a@example.org", "Late", "Overdue"),
            ("a", "Alex", "a@example.org", "Soon", "Due soon"),
            ("b", "Blair", "b@example.org", "Soon", "Due soon"),
        ], columns=["Staff page ID", "Staff", "Email", "Course", "Status"])
        report["Category"] = "Admin"
        report["Next due"] = None
        staff = pd.DataFrame({"Name": ["Alex", "Blair"]})
        courses = pd.DataFrame({"course_name": ["Late", "Soon"]})
        load.return_value = staff, courses, pd.DataFrame()
        summary = pd.DataFrame({"Status": ["Overdue", "Due soon"], "Count": [1, 2]})
        reminder_report.return_value = report, [], summary, 0
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app_pages/reminders.py"))
        app.secrets["app"] = {"NOTION_TOKEN": "test", "NOTION_DATA_SOURCE_ID": "test", "RESEND_API_KEY": "test"}
        app.run()
        self.assertFalse(app.exception)
        app.toggle[0].set_value(False).run()
        app.checkbox[0].check().run()
        app.multiselect[0].set_value(["Overdue"]).run()
        self.assertEqual(app.selectbox[0].options, ["Alex"])
        self.assertIn("Late", app.text[0].value)
        self.assertNotIn("Soon", app.text[0].value)
        app.checkbox[1].check().run()
        next(b for b in app.button if b.label == "Send reminders").click().run()
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "a@example.org")
        for body in send.call_args.args[3:]:
            self.assertIn("Late", body)
            self.assertNotIn("Soon", body)

        app.multiselect[0].set_value([]).run()
        self.assertFalse(app.exception)
        self.assertNotIn("Send reminders", [b.label for b in app.button])
