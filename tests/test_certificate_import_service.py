import unittest
from datetime import date
from unittest.mock import Mock, patch

import pandas as pd

from certificate_import_service import save_certificate


class CertificateImportTests(unittest.TestCase):
    def test_existing_record_without_evidence_gets_attachment(self):
        helper = Mock()
        helper.get_data_source_pages_as_dataframe.return_value = pd.DataFrame([{
            "notion_page_id": "r1", "staff_relation": ["s1"], "course_relation": ["c1"],
            "completion_date": "2026-12-01",
        }])
        helper.get_page.return_value = {"properties": {"evidence": {"files": []}}}
        with patch("certificate_import_service.attach_certificate") as attach:
            result = save_certificate(helper, "s1", "c1", date(2026, 12, 1), "Alex", "Fire", 1, "cert.png", b"image")
        self.assertEqual(result["state"], "saved")
        attach.assert_called_once_with(helper, "r1", "cert.png", b"image")
        helper.new_page_to_data_source.assert_not_called()

    def test_existing_evidence_is_preserved(self):
        helper = Mock()
        helper.get_data_source_pages_as_dataframe.return_value = pd.DataFrame([{
            "notion_page_id": "r1", "staff_relation": ["s1"], "course_relation": ["c1"],
            "completion_date": "2026-12-01",
        }])
        helper.get_page.return_value = {"properties": {"evidence": {"files": [
            {"type": "file", "name": "existing.png", "file": {"url": "https://example.org/file"}}
        ]}}}
        with patch("certificate_import_service.attach_certificate") as attach:
            result = save_certificate(helper, "s1", "c1", date(2026, 12, 1), "Alex", "Fire", 1, "cert.png", b"image")
        self.assertEqual(result["state"], "duplicate")
        attach.assert_not_called()


if __name__ == "__main__":
    unittest.main()
