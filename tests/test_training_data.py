import unittest
from datetime import date

import pandas as pd

from training_data import as_date, calculate_training, completion_properties, course_link, has_completion, matrix_view, renewal_date


class TrainingTests(unittest.TestCase):
    def test_course_links_and_dates(self):
        self.assertIsNone(course_link(float("nan")))
        self.assertIsNone(course_link(None))
        self.assertIsNone(course_link("not a URL"))
        self.assertEqual(course_link(" https://example.org/course "), "https://example.org/course")
        self.assertEqual(as_date("2026-12-22"), date(2026, 12, 22))

    def test_completion_properties(self):
        completed = date(2024, 2, 29)
        self.assertEqual(renewal_date(completed, 1), date(2025, 2, 28))
        self.assertIsNone(renewal_date(completed, 0))
        with self.assertRaises(ValueError):
            renewal_date(completed, None)
        props = completion_properties("staff-1", "course-1", "Alex", "Fire", completed, 1)
        self.assertEqual(props["next_due_date"]["date"]["start"], "2025-02-28")
        records = pd.DataFrame([{
            "staff_relation": ["staff1"], "course_relation": ["course1"], "completion_date": "2024-02-29"
        }])
        self.assertTrue(has_completion(records, "staff-1", "course-1", completed))
        self.assertNotIn("next_due_date", completion_properties("s", "c", "Alex", "Induction", completed, 0))

    def test_required_pairs_and_renewals(self):
        staff = pd.DataFrame([
            {"Name": "Alex", "training_cat": "doctor", "Archive": False, "notion_page_id": "s1"},
            {"Name": "Sam", "training_cat": "nurse", "Archive": False, "notion_page_id": "s2"},
            {"Name": "Pat", "training_cat": "", "Archive": False, "notion_page_id": "s3"},
            {"Name": "Lee", "training_cat": "doctor", "Archive": True, "notion_page_id": "s4"},
        ])
        courses = pd.DataFrame([
            {"course_name": "Fire", "departments": "doctor\\|nurse", "frequency": 1, "notion_page_id": "c1"},
            {"course_name": "Induction", "departments": "doctor", "frequency": 0, "notion_page_id": "c2"},
        ])
        records = pd.DataFrame([
            {"staff_relation": ["s1"], "course_relation": ["c1"], "completion_date": "2024-01-01"},
            {"staff_relation": ["s1"], "course_relation": ["c2"], "completion_date": "2024-01-01"},
        ])
        rows, missing = calculate_training(staff, courses, records, date(2026, 12, 21))
        self.assertEqual(missing, ["Pat"])
        self.assertEqual(rows["Status"].tolist(), ["Overdue", "Valid", "Not completed"])
        self.assertIsNone(rows.iloc[1]["Next due"])
        matrix = matrix_view(rows).set_index("Staff")
        self.assertEqual(matrix.loc["Sam", "Induction"], "—")
        self.assertEqual(matrix.loc["Sam", "Fire"], "Not completed")

    def test_latest_completion_wins(self):
        staff = pd.DataFrame([{"Name": "Alex", "training_cat": "admin", "notion_page_id": "s1"}])
        courses = pd.DataFrame([{"course_name": "Fire", "departments": "admin", "frequency": 1, "notion_page_id": "c1"}])
        records = pd.DataFrame([
            {"staff_relation": ["s1"], "course_relation": ["c1"], "completion_date": "2024-01-01"},
            {"staff_relation": ["s1"], "course_relation": ["c1"], "completion_date": "2026-12-01"},
        ])
        rows, _ = calculate_training(staff, courses, records, date(2026, 12, 21))
        self.assertEqual(rows.iloc[0]["Status"], "Valid")
        self.assertEqual(rows.iloc[0]["Next due"], date(2027, 12, 1))


if __name__ == "__main__":
    unittest.main()
