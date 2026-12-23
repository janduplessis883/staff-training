import sqlite3
import time

import streamlit as st

from login_widgets import authenticator_input
from training_auth import SESSION_SECONDS, authenticate, valid_secret

st.set_page_config(
    page_title="Staff training",
    page_icon=":material/school:",
    layout="wide",
)


def require_authentication() -> None:
    """Require both factors before registering or running protected pages."""
    app_secrets = st.secrets.get("app", {})
    expected = app_secrets.get("PASSWORD", "")
    secret = app_secrets.get("TOTP_SECRET", "")
    if not isinstance(expected, str) or not expected or not valid_secret(secret):
        st.error("Authentication is not configured. Ask the administrator to complete authenticator setup.")
        st.stop()

    expires = st.session_state.get("mfa_expires_at", 0)
    if expires > time.monotonic():
        return
    if expires:
        st.session_state.clear()

    _, login_column, _ = st.columns([1, 1.2, 1])
    with login_column:
        st.title("Mandatory Staff Training")
        st.caption("Administrator sign-in · Two-factor authentication")
        attempt = st.session_state.get("mfa_attempt", 0)
        if error := st.session_state.pop("mfa_error", None):
            st.error(error)
        with st.form("mfa_login", border=False, clear_on_submit=True):
            password = st.text_input("Password", type="password")
            code = authenticator_input(key=f"mfa_code_{attempt}")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                result = authenticate(password, code, expected, secret)
            except (sqlite3.Error, OSError):
                st.error("Authentication is temporarily unavailable. Contact the administrator.")
                st.stop()
            if result == "ok":
                st.session_state.clear()
                st.session_state.mfa_expires_at = time.monotonic() + SESSION_SECONDS
                st.rerun()
            # Rotate the component identity to clear its persistent value after
            # every unsuccessful attempt, even if clear_on_submit is unsupported.
            st.session_state.mfa_attempt = attempt + 1
            st.session_state.mfa_error = (
                "Too many unsuccessful attempts. Wait one minute before trying again."
                if result == "locked" else
                "Incorrect password or authenticator code. Use a fresh code."
            )
            st.rerun()
    st.stop()


require_authentication()

page = st.navigation([
    st.Page("app_pages/training_list.py", title="Training list", icon=":material/list_alt:", default=True),
    st.Page("app_pages/training_matrix.py", title="Training matrix", icon=":material/grid_on:"),
    st.Page("app_pages/completion_entry.py", title="Completion entry", icon=":material/add_task:"),
    st.Page("app_pages/certificate_import.py", title="Scan certificates", icon=":material/document_scanner:"),
    st.Page("app_pages/certificates.py", title="Certificates", icon=":material/description:"),
    st.Page("app_pages/reminders.py", title="Training reminders", icon=":material/mail:"),
], position="top")
with st.sidebar:
    if st.button("Sign out", icon=":material/logout:"):
        st.session_state.clear()
        st.rerun()

page.run()
