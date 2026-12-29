import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from certificate_extraction import image_key
from certificate_import_service import save_certificate


class CertificateRetryTests(unittest.TestCase):
    def test_retry_buttons_use_confirmed_target_even_if_extraction_would_match(self):
        upload = Mock()
        upload.name = "certificate.png"
        upload.getvalue.return_value = b"\x89PNG\r\n\x1a\nimage"
        staff = pd.DataFrame([{"notion_page_id": "s1", "Name": "Alex"},
                              {"notion_page_id": "s2", "Name": "Sam"}])
        courses = pd.DataFrame([{"notion_page_id": "c1", "course_name": "Fire", "frequency": 1}])
        confirmed = ("s2", "c1", date(2024, 2, 3))
        for state, label in [("saved", "Upload missing evidence to Notion"),
                             ("duplicate", "Retry duplicate evidence attachments"),
                             ("attachment pending", "Retry attachment")]:
            with self.subTest(state=state), patch("requests.get") as get, patch("streamlit.image"), \
                    patch("streamlit.file_uploader", return_value=[upload]), patch("notionhelper.NotionHelper"), \
                    patch("training_data.load_training", return_value=(staff, courses, None)), \
                    patch("certificate_import_service.save_certificate", return_value={"state": "saved"}) as save:
                get.return_value.json.return_value = {"data": [
                    {"id": str(i), "architecture": {"input_modalities": ["image"]}} for i in range(12)
                ]}
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app_pages/certificate_import.py"))
                app.secrets["app"] = {"NOTION_TOKEN": "test", "NOTION_DATA_SOURCE_ID": "staff"}
                app.session_state["certificate_batch"] = {image_key(upload.getvalue()): {
                    "state": state, "confirmed": confirmed, "record_id": "r1",
                    "fields": {"staff_name": "Alex", "course": "Fire", "completion_date": "2024-01-01"},
                }}
                app.run()
                self.assertFalse(app.exception)
                next(button for button in app.button if button.label == label).click().run()
                self.assertFalse(app.exception)
                self.assertEqual(save.call_args.args[1:4], confirmed)
                self.assertEqual(save.call_args.kwargs, {"existing_only": True, "expected_id": "r1"})

    @patch("certificate_import_service.attach_certificate")
    def test_retry_never_switches_records_or_creates_a_replacement(self, attach):
        helper = Mock()
        helper.get_data_source_pages_as_dataframe.return_value = pd.DataFrame([{
            "notion_page_id": "replacement", "staff_relation": ["s1"], "course_relation": ["c1"],
            "completion_date": "2024-02-03",
        }])
        result = save_certificate(helper, "s1", "c1", date(2024, 2, 3), "Alex", "Fire", 1,
                                  "cert.png", b"image", existing_only=True, expected_id="original")
        self.assertEqual(result["state"], "review")
        helper.new_page_to_data_source.assert_not_called()
        attach.assert_not_called()
