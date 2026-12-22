import streamlit as st

st.set_page_config(
    page_title="Staff training",
    page_icon=":material/school:",
    layout="wide",
)


def require_password() -> None:
    """Gate the app with the password stored in Streamlit secrets."""
    app_secrets = st.secrets.get("app", {})
    expected = app_secrets.get("PASSWORD", "")
    if not expected:
        st.error("Set PASSWORD in .streamlit/secrets.toml before using the app.")
        st.stop()

    if st.session_state.get("authenticated"):
        return

    _, login_column, _ = st.columns([1, 1.2, 1])
    with login_column:
        st.title("Mandatory Staff Training")
        st.caption("Administrator sign-in")
        with st.form("login", border=False):
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        if password == expected:
            st.session_state.authenticated = True
            st.rerun()
        st.error("Incorrect password.")
    st.stop()


require_password()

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
        st.session_state.authenticated = False
        st.rerun()

page.run()
