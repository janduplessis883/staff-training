import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

from training_evidence import attach_certificate, certificate_file, evidence_files, download_certificate


class EvidenceTests(unittest.TestCase):
    def test_evidence_metadata(self):
        page = {"properties": {"evidence": {"files": [
            {"name": "certificate.png", "type": "file", "file": {"url": "https://example.org/file"}},
            {"name": "external.pdf", "type": "external", "external": {"url": "https://example.org/pdf"}},
        ]}}}
        files = evidence_files(page)
        self.assertEqual([f["type"] for f in files], ["file", "external"])
        self.assertEqual(files[0]["name"], "certificate.png")
        with self.assertRaises(ValueError):
            download_certificate("http://example.org/file")

    def test_validation_and_attachment(self):
        upload = BytesIO(b"%PDF-1.7 certificate")
        upload.name = "../certificate.pdf"
        name, data = certificate_file(upload)
        self.assertEqual(name, "certificate.pdf")
        helper = Mock()

        def attach(record_id, property_name, path, filename):
            self.assertEqual((record_id, property_name, filename), ("record", "evidence", name))
            self.assertEqual(Path(path).read_bytes(), data)
            return {"object": "page"}

        helper.one_step_file_to_page_property.side_effect = attach
        attach_certificate(helper, "record", name, data)
        path = helper.one_step_file_to_page_property.call_args.args[2]
        self.assertFalse(Path(path).exists())

    def test_rejects_wrong_type_and_failed_attachment(self):
        upload = BytesIO(b"not a PDF")
        upload.name = "certificate.pdf"
        with self.assertRaises(ValueError):
            certificate_file(upload)
        helper = Mock()
        helper.one_step_file_to_page_property.return_value = {"object": "error"}
        with self.assertRaises(RuntimeError):
            attach_certificate(helper, "record", "certificate.pdf", b"%PDF-1.7")


if __name__ == "__main__":
    unittest.main()
