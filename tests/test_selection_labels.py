import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from training_ui import distinct_labels


class SelectionTests(unittest.TestCase):
    def test_shared_suffix_uses_full_id_and_unique_labels_stay_plain(self):
        labels = distinct_labels({"a12345678": "Fire", "b12345678": "Fire", "c": "First aid"})
        self.assertEqual(len(set(labels.values())), 3)
        self.assertEqual(labels["c"], "First aid")

    @patch("notionhelper.NotionHelper")
    @patch("training_data.load_training")
    def test_second_staff_and_course_save_correct_ids_and_plain_names(self, load, helper):
        staff = pd.DataFrame([dict(notion_page_id=k, Name="Alex", training_cat="Admin")
                              for k in ("staff-1", "staff-2")])
        courses = pd.DataFrame([dict(notion_page_id=k, course_name="Fire", departments="Admin", frequency=1)
                                for k in ("course-1", "course-2")])
        load.return_value = staff, courses, pd.DataFrame()
        helper.return_value.get_data_source_pages_as_dataframe.return_value = pd.DataFrame()
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app_pages/completion_entry.py"))
        app.secrets["app"] = {"NOTION_TOKEN": "test", "NOTION_DATA_SOURCE_ID": "test"}
        app.run()
        for widget in app.selectbox:
            self.assertEqual(len(set(widget.options)), 2)
        app.selectbox[0].select("staff-2").run()
        app.selectbox[1].select("course-2").run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        props = helper.return_value.new_page_to_data_source.call_args.kwargs["page_properties"]
        self.assertEqual(props["staff_relation"]["relation"], [{"id": "staff-2"}])
        self.assertEqual(props["course_relation"]["relation"], [{"id": "course-2"}])
        self.assertTrue(props["Name"]["title"][0]["text"]["content"].startswith("Alex — Fire — "))
