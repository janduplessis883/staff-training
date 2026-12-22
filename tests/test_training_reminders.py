import unittest
from datetime import date

import pandas as pd

from training_reminders import reminder_message, reminder_report, valid_email


class ReminderTests(unittest.TestCase):
    def test_status_summary_and_personalised_report(self):
        staff = pd.DataFrame([{"Name": "Alex", "Email": "alex@example.org", "training_cat": "admin", "notion_page_id": "s1"}])
        courses = pd.DataFrame([
            {"course_name": name, "departments": "admin", "frequency": 1, "notion_page_id": name}
            for name in ["Missing", "Late", "Soon", "Valid"]
        ])
        records = pd.DataFrame([
            {"staff_relation": ["s1"], "course_relation": [name], "completion_date": "2025-01-01", "next_due_date": due}
            for name, due in [("Late", "2026-12-01"), ("Soon", "2026-12-25"), ("Valid", "2027-06-01")]
        ])
        report, missing, summary, review = reminder_report(staff, courses, records, date(2026, 12, 21), 30)
        self.assertEqual(dict(zip(summary.Status, summary.Count)), {"Due soon": 1, "Outstanding": 1, "Overdue": 1, "Valid": 1})
        self.assertEqual(len(report), 3)
        self.assertFalse(missing)
        self.assertEqual(review, 0)
        _, body, text = reminder_message("Alex", report, "<Please review>")
        self.assertIn("&lt;Please review&gt;", body)
        self.assertIn("Missing", text)
        self.assertTrue(valid_email("alex@example.org"))
        self.assertFalse(valid_email(None))


if __name__ == "__main__":
    unittest.main()
