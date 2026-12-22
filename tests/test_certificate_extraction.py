import json
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from certificate_extraction import confirmed_fields, extract_certificate, image_key, suggested_id


class ExtractionTests(unittest.TestCase):
    def test_openrouter_requires_its_endpoint_and_key(self):
        with self.assertRaises(ValueError):
            extract_certificate(b"image", "model", "https://example.org/v1", "key", "OpenRouter")
        with self.assertRaises(ValueError):
            extract_certificate(b"image", "model", "https://openrouter.ai/api/v1", "", "OpenRouter")
        session = MagicMock()
        response = session.post.return_value
        response.status_code = 200
        response.json.return_value = {"choices": [{"message": {"content": '{"staff_name":"Alex","course":"Fire","completion_date":"2026-12-01"}'}}]}
        with patch("certificate_extraction.requests.Session") as factory:
            factory.return_value.__enter__.return_value = session
            result = extract_certificate(b"image", "model", "https://openrouter.ai/api/v1", "key", "OpenRouter")
        self.assertEqual(result["staff_name"], "Alex")
        self.assertEqual(session.post.call_args.args[0], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(session.post.call_args.kwargs["headers"]["Authorization"], "Bearer key")

    def test_automatic_matches_require_unique_names_and_valid_date(self):
        people = {"s1": {"Name": "Alex Smith"}}
        courses = {"c1": {"course_name": "Fire Safety"}}
        fields = {"staff_name": " alex smith ", "course": "Fire Safety", "completion_date": "2026-12-01"}
        self.assertEqual(confirmed_fields(fields, people, courses, date(2026, 12, 22)),
                         ("s1", "c1", date(2026, 12, 1)))
        self.assertIsNone(confirmed_fields(fields, dict(people, s2=people["s1"]), courses, date(2026, 12, 22)))
        self.assertIsNone(confirmed_fields(dict(fields, course="Fire"), people, courses, date(2026, 12, 22)))
        self.assertIsNone(confirmed_fields(dict(fields, completion_date="2027-01-01"), people, courses, date(2026, 12, 22)))

    def test_local_structured_response(self):
        session = MagicMock()
        response = session.post.return_value
        response.status_code = 200
        response.json.return_value = {"choices": [{"message": {"content": json.dumps({
            "staff_name": "Alex Smith", "course": "Fire Safety", "completion_date": "2026-12-01"
        })}}]}
        with patch("certificate_extraction.requests.Session") as factory:
            factory.return_value.__enter__.return_value = session
            result = extract_certificate(b"image", "vision-model", "http://127.0.0.1:8000/v1", "test-key")
        self.assertEqual(result["staff_name"], "Alex Smith")
        self.assertEqual(session.post.call_args.args[0], "http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(session.post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertFalse(session.trust_env)

    def test_matching_is_conservative(self):
        self.assertEqual(suggested_id("Fire Safety", {"c1": "Fire Safety", "c2": "First Aid"}), "c1")
        self.assertIsNone(suggested_id("Alex Smith", {"s1": "Alex Smith", "s2": "Alex Smith"}))
        self.assertIsNone(suggested_id(None, {"s1": "Alex Smith"}))
        self.assertEqual(image_key(b"same"), image_key(b"same"))


if __name__ == "__main__":
    unittest.main()
