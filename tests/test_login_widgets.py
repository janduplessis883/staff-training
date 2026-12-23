import unittest
from unittest.mock import Mock, patch

from login_widgets import authenticator_input


class LoginWidgetTests(unittest.TestCase):
    def test_shadcn_is_preferred_and_preserves_leading_zero(self):
        component = Mock()
        component.input_otp.return_value = "012345"
        with patch("login_widgets.shadcn", component):
            self.assertEqual(authenticator_input("mfa_code_1"), "012345")
        component.input_otp.assert_called_once_with(
            "Google Authenticator code", max_length=6, pattern="digits", key="mfa_code_1"
        )

    def test_unexpected_non_string_component_value_is_rejected(self):
        component = Mock()
        component.input_otp.return_value = 123456
        with patch("login_widgets.shadcn", component):
            self.assertEqual(authenticator_input("mfa_code_1"), "")


if __name__ == "__main__":
    unittest.main()
