import streamlit as st

from training_data import load_training, today_london
from training_reminders import REMINDER_STATUSES, reminder_message, reminder_report, send_reminder, valid_email
from training_ui import show_category_gaps

st.title("Training reminders")
st.caption("Generate a report from Notion and email each selected staff member their outstanding training list.")

with st.sidebar:
    st.header("Reminder settings")
    days_ahead = st.number_input("Include training due within (days)", min_value=0, max_value=365, value=30)
    if st.button("Refresh from Notion"):
        load_training.clear()
    test_mode = st.toggle("Testing mode", value=True, help="Redirect all emails to the test address.")
    test_email = st.text_input("Test email address", value="jan.duplessis@nhs.net") if test_mode else ""

try:
    secrets = st.secrets["app"]
    staff, courses, records = load_training(secrets["NOTION_TOKEN"], secrets["NOTION_DATA_SOURCE_ID"])
    report, missing, summary, review_count = reminder_report(staff, courses, records, today_london(), int(days_ahead))
except Exception as error:
    st.error(f"Unable to load the training report ({type(error).__name__}).")
    st.stop()

if staff.empty or courses.empty:
    st.warning("The staff directory or course catalogue is empty. Check the Notion sources.")
    st.stop()

show_category_gaps(missing)
if not summary["Count"].sum() and not review_count:
    st.warning("No required training pairs were found. Check staff categories and course departments.")
    st.stop()

metrics = st.columns(4)
metrics[0].metric("Staff needing reminders", report["Staff page ID"].nunique())
metrics[1].metric("Not completed", int(report["Status"].eq("Not completed").sum()))
metrics[2].metric("Overdue", int(report["Status"].eq("Overdue").sum()))
metrics[3].metric("Due soon", int(report["Status"].eq("Due soon").sum()))

st.subheader("Training status overview")
st.caption("Counts required staff/course pairs. Outstanding means no dated completion; each item appears in one status.")
st.bar_chart(summary, x="Status", y="Count", horizontal=True, sort=False, width="stretch",
             alt="Required training counts by due soon, outstanding, overdue and valid status.")
if review_count:
    st.warning(f"{review_count} additional training item(s) need configuration review.")

if report.empty:
    if missing or review_count:
        st.info("No reminders are due for the assessed courses. Resolve the warnings above to verify coverage.")
    else:
        st.success("No outstanding training matches the current settings.")
    st.stop()

st.subheader("Training report")
statuses = st.multiselect("Report statuses", REMINDER_STATUSES, default=REMINDER_STATUSES)
report = report[report["Status"].isin(statuses)]
display = report[["Staff", "Category", "Course", "Status", "Next due"]]
st.dataframe(display, hide_index=True, width="stretch", alt="Outstanding mandatory training by staff member.")
st.download_button("Download report as CSV", display.to_csv(index=False).encode("utf-8-sig"),
                   file_name="training_reminders.csv", mime="text/csv")

if report.empty:
    st.info("Select a status with matching training to send reminders.")
    st.stop()

st.subheader("Email reminders")
st.caption("Each recipient gets one email containing their own courses matching the selected report statuses.")
people = report[["Staff page ID", "Staff", "Email"]].drop_duplicates("Staff page ID")
eligible = people[people["Email"].map(valid_email)]
if len(eligible) < len(people):
    st.warning(f"{len(people) - len(eligible)} staff member(s) have no valid Notion email and cannot be sent reminders.")
    st.write(", ".join(people.loc[~people["Email"].map(valid_email), "Staff"]))
if eligible.empty:
    st.stop()

names = eligible.set_index("Staff page ID")["Staff"].to_dict()
emails = eligible.set_index("Staff page ID")["Email"].to_dict()
all_staff = st.checkbox("Select all eligible staff")
selected = list(names) if all_staff else st.multiselect(
    "Select staff to email", list(names), format_func=lambda identifier: names[identifier],
)
message = st.text_area("Optional message for all selected staff")
if not selected:
    st.info("Select staff members to preview and send reminders.")
    st.stop()

preview_id = st.selectbox("Preview email for", selected, format_func=lambda identifier: names[identifier])
preview_rows = report[report["Staff page ID"].eq(preview_id)]
subject, html_body, text = reminder_message(names[preview_id], preview_rows, message)
st.caption(f"To · {test_email if test_mode else emails[preview_id]}  |  Subject · {subject}")
st.html(html_body)
with st.expander("Plain-text email preview"):
    st.text(text)
if test_mode:
    st.warning("Testing mode is on. All selected reminders will go to the test address.")
batch_rows = report[report["Staff page ID"].isin(selected)]
batch = (test_mode, test_email, message, batch_rows.to_json(orient="records"))
if st.session_state.get("reminder_batch") != batch:
    st.session_state.reminder_confirmed = False
    st.session_state.reminder_batch = batch

destination = "the test address" if test_mode else "live staff addresses"
confirmed = st.checkbox(f"Confirm sending {len(selected)} email(s) to {destination}", key="reminder_confirmed")
api_key = secrets.get("RESEND_API_KEY", "")
if not api_key:
    st.error("Set RESEND_API_KEY in Streamlit secrets to send emails.")
if test_mode and not valid_email(test_email):
    st.error("Enter a valid test email address.")

can_send = confirmed and bool(api_key) and (not test_mode or valid_email(test_email))
if st.button("Send reminders", type="primary", disabled=not can_send) and can_send:
    # Consume confirmation before delivery, even if the run is interrupted.
    del st.session_state.reminder_batch
    results = []
    for identifier in selected:
        rows = report[report["Staff page ID"].eq(identifier)]
        subject, body, text = reminder_message(names[identifier], rows, message)
        recipient = test_email if test_mode else emails[identifier]
        success, detail = send_reminder(api_key, recipient, subject, body, text)
        results.append({"Staff": names[identifier], "Recipient": recipient, "Result": detail})
    st.session_state.reminder_results = results
    st.rerun()

if results := st.session_state.pop("reminder_results", None):
    st.dataframe(results, hide_index=True)
    st.info("Check the results before sending another batch.")
