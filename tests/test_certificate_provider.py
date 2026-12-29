import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from streamlit.testing.v1 import AppTest


class CertificateProviderTests(unittest.TestCase):
    def scanner(self, key):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app_pages/certificate_import.py"))
        app.secrets["app"] = {"OPENROUTER_API_KEY": key}
        return app.run()

    @patch("requests.get")
    def test_local_scanning_works_before_and_after_openrouter_failure(self, get):
        get.side_effect = requests.Timeout()
        app = self.scanner("offline")
        get.assert_not_called()
        self.assertEqual(app.text_input[0].label, "Vision model")
        app.selectbox[0].select("OpenRouter").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.error)
        self.assertGreater(get.call_args.kwargs["timeout"], 0)
        app.selectbox[0].select("Local").run()
        self.assertFalse(app.error)
        self.assertTrue(app.text_input)
        get.assert_called_once()

    @patch("requests.get")
    def test_unavailable_catalogues_keep_provider_selector(self, get):
        for status, payload in [(503, {}), (200, {}), (200, {"data": []})]:
            with self.subTest(status=status, payload=payload):
                get.return_value.status_code = status
                get.return_value.json.return_value = payload
                app = self.scanner("unavailable")
                app.selectbox[0].select("OpenRouter").run()
                self.assertFalse(app.exception)
                self.assertTrue(app.error)
                self.assertEqual(len(app.selectbox), 1)

    @patch("requests.get")
    def test_single_vision_model_is_selected_and_cached(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"data": [
            None, {"architecture": None}, {"id": "text", "architecture": {"input_modalities": ["text"]}},
            {"id": "vision", "architecture": {"input_modalities": ["image"]}},
        ]}
        app = self.scanner("one-model")
        app.selectbox[0].select("OpenRouter").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[1].value, "vision")
        app.checkbox[0].check().run()
        get.assert_called_once()
