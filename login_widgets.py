"""OTP entry UI; verification remains entirely in training_auth."""
import streamlit as st

try:
    import streamlit_shadcn_ui as shadcn
except ModuleNotFoundError as error:
    if error.name != "streamlit_shadcn_ui":
        raise
    shadcn = None


def authenticator_input(key: str) -> str:
    label = "Google Authenticator code"
    if shadcn is None:
        return st.text_input(
            label, type="password", max_chars=6, autocomplete="one-time-code",
            help="Enter the current six-digit code from your authenticator app.",
            key=key,
        )
    code = shadcn.input_otp(label, max_length=6, pattern="digits", key=key)
    # Never trust the browser to enforce the type or length.
    return code if isinstance(code, str) else ""
