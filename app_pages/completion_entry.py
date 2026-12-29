import streamlit as st
import pandas as pd
from notionhelper import NotionHelper

from training_data import (
    RECORD_SOURCE, as_date, calculate_training, categories, completion_properties, course_link, course_reference, has_completion,
    load_training, page_id, relations, renewal_date, today_london,
)
from training_ui import distinct_labels
from training_evidence import attach_certificate, certificate_file

st.title("Completion entry")
st.caption("Record a completed course in the Mandatory Training Records database.")
with st.sidebar:
    outstanding_only = st.toggle(
        "Outstanding courses only", value=True,
        help="Show courses not completed, overdue or due within 30 days.",
    )
if st.session_state.get("completion_saved"):
    st.success("Completion saved to Notion.")
    del st.session_state["completion_saved"]

try:
    secrets = st.secrets["app"]
    token = secrets["NOTION_TOKEN"]
    staff, courses, records = load_training(token, secrets["NOTION_DATA_SOURCE_ID"])
except Exception as error:
    st.error(f"Unable to load Notion data ({type(error).__name__}).")
    st.stop()

pending = st.session_state.get("pending_evidence")
if pending:
    st.warning("The completion was created, but its certificate could not be confirmed. Check the record in Notion before retrying.")
    st.link_button("Open training record", f"https://app.notion.com/{pending}")
    retry_file = st.file_uploader("Certificate to attach", type=["pdf", "png", "jpg", "jpeg"], max_upload_size=20)
    if retry_file:
        try:
            retry_name, retry_data = certificate_file(retry_file)
        except ValueError as error:
            st.error(str(error))
        else:
            if st.button("Retry certificate attachment", type="primary"):
                try:
                    helper = NotionHelper(notion_token=token, max_retries=0, request_timeout=30.0)
                    attach_certificate(helper, pending, retry_name, retry_data)
                except Exception as error:
                    st.error(f"Could not confirm attachment ({type(error).__name__}). Check Notion before retrying.")
                else:
                    del st.session_state["pending_evidence"]
                    st.session_state["completion_saved"] = True
                    load_training.clear()
                    st.rerun()
    if st.button("Finish without another upload"):
        del st.session_state["pending_evidence"]
        st.session_state["completion_saved"] = True
        load_training.clear()
        st.rerun()
    st.stop()

people = {
    row["notion_page_id"]: row for row in staff.to_dict("records")
    if row.get("Archive") is not True and categories(row.get("training_cat"))
}
if not people:
    st.info("No active staff with a training category are available.")
    st.stop()

staff_labels = distinct_labels({
    key: f"{row.get('Name') or 'Unnamed employee'} · {row['training_cat']}"
    for key, row in people.items()
})
staff_id = st.selectbox("Staff member", sorted(people, key=staff_labels.__getitem__), format_func=staff_labels.__getitem__)
staff_categories = categories(people[staff_id]["training_cat"])
required = {
    row["notion_page_id"]: row for row in courses.to_dict("records")
    if staff_categories.intersection(categories(row.get("departments")))
}
if not required:
    st.info("No required courses were found for this staff member.")
    st.stop()

if outstanding_only:
    training, _ = calculate_training(
        pd.DataFrame([people[staff_id]]), courses, records, today_london(), due_days=30,
    )
    outstanding = set(training.loc[
        training["Status"].isin(["Not completed", "Overdue", "Due soon"]), "Course ID"
    ])
    required = {identifier: course for identifier, course in required.items() if course_reference(course) in outstanding}
    if not required:
        st.info("No outstanding courses found. Turn off the sidebar filter to view all applicable courses.")
        st.stop()

course_labels = distinct_labels({
    key: row.get("course_name") or "Unnamed course" for key, row in required.items()
})
course_id = st.selectbox("Course", sorted(required, key=course_labels.__getitem__), format_func=course_labels.__getitem__)
course = required[course_id]
completed = st.date_input("Completion date", value=today_london(), max_value=today_london())
upload = st.file_uploader(
    "Certificate (optional)", type=["pdf", "png", "jpg", "jpeg"], max_upload_size=20,
    help="Attach a PDF, PNG or JPEG certificate to the Notion evidence property. Maximum 20 MB.",
)
certificate = None
upload_valid = True
if upload:
    try:
        certificate = certificate_file(upload)
    except ValueError as error:
        st.error(str(error))
        upload_valid = False
try:
    due = renewal_date(completed, course.get("frequency"))
except ValueError as error:
    st.error(str(error))
    st.stop()

st.write(f"**Next due** · {due.strftime('%d/%m/%Y') if due else 'No expiry (one-off training)'}")
if url := course_link(course.get("course_url")):
    st.link_button("Open course", url)

history = sorted({
    day for record in records.to_dict("records")
    if page_id(staff_id) in relations(record.get("staff_relation"))
    and page_id(course_id) in relations(record.get("course_relation"))
    and (day := as_date(record.get("completion_date")))
}, reverse=True)
if history:
    st.caption("Previous completions · " + ", ".join(day.strftime("%d/%m/%Y") for day in history))
duplicate = has_completion(records, staff_id, course_id, completed)
if duplicate:
    st.warning("This completion date is already recorded for this staff member and course.")

if st.button("Save completion to Notion", type="primary", disabled=duplicate or not upload_valid):
    try:
        helper = NotionHelper(notion_token=token, max_retries=0, request_timeout=30.0)
        fresh = helper.get_data_source_pages_as_dataframe(
            RECORD_SOURCE, columns=["staff_relation", "course_relation", "completion_date"]
        )
        if has_completion(fresh, staff_id, course_id, completed):
            load_training.clear()
            st.warning("This completion already exists in Notion. Refresh the page to see it.")
        else:
            properties = completion_properties(
                staff_id, course_id, people[staff_id].get("Name") or "Unnamed employee",
                course.get("course_name") or "Unnamed course", completed, course.get("frequency"),
            )
            created = helper.new_page_to_data_source(RECORD_SOURCE, page_properties=properties)
            if certificate:
                record_id = created["id"]
                st.session_state["pending_evidence"] = record_id
                try:
                    attach_certificate(helper, record_id, *certificate)
                except Exception:
                    load_training.clear()
                    st.rerun()
                del st.session_state["pending_evidence"]
            load_training.clear()
            st.session_state["completion_saved"] = True
            st.rerun()
    except Exception as error:
        load_training.clear()
        st.error(f"Could not confirm the save ({type(error).__name__}). Check Notion before retrying.")
