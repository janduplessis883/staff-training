import streamlit as st
from notionhelper import NotionHelper

from training_data import RECORD_SOURCE, course_link, load_training, page_id, relations
from training_evidence import download_certificate, evidence_files


@st.cache_data(ttl=300, show_spinner="Finding certificates in Notion…")
def certificate_index(token):
    helper = NotionHelper(notion_token=token, max_retries=3, request_timeout=30)
    return {
        row["notion_page_id"]: [item["name"] for item in files]
        for row in helper.get_data_source_pages_as_json(RECORD_SOURCE)
        if (files := evidence_files({"properties": row}))
    }


st.title("Certificate viewer")
st.caption("Preview certificates attached to mandatory training records.")
try:
    secrets = st.secrets["app"]
    token = secrets["NOTION_TOKEN"]
    staff, courses, records = load_training(token, secrets["NOTION_DATA_SOURCE_ID"])
    index = certificate_index(token)
except Exception as error:
    st.error(f"Unable to load certificates from Notion ({type(error).__name__}).")
    st.stop()

if st.button("Refresh certificate list"):
    certificate_index.clear()
    load_training.clear()
    st.rerun()
if not index:
    st.info("No certificates are attached to training records yet.")
    st.stop()

people = {page_id(row["notion_page_id"]): row.get("Name") or "Unknown staff" for row in staff.to_dict("records")}
subjects = {page_id(row["notion_page_id"]): row.get("course_name") or "Unknown course" for row in courses.to_dict("records")}
labels = {}
for record in records.to_dict("records"):
    identifier = record["notion_page_id"]
    if identifier not in index:
        continue
    person = next(iter(relations(record.get("staff_relation"))), "")
    course = next(iter(relations(record.get("course_relation"))), "")
    labels[identifier] = f"{people.get(person, 'Unknown staff')} · {subjects.get(course, 'Unknown course')} · {record.get('completion_date') or 'Undated'}"
if not labels:
    st.info("Refresh the certificate list to load the latest records.")
    st.stop()

record_id = st.selectbox("Training record", sorted(labels, key=labels.get), format_func=labels.get)
try:
    # Fetch a fresh signed URL whenever the selected record is displayed.
    helper = NotionHelper(notion_token=token, max_retries=3, request_timeout=30)
    files = evidence_files(helper.get_page(record_id, expand_child_pages=False))
except Exception as error:
    st.error(f"Unable to retrieve the certificate ({type(error).__name__}).")
    st.stop()
if not files:
    st.info("This record no longer has an attached certificate.")
    st.stop()

selected = st.selectbox("Certificate", range(len(files)), format_func=lambda i: files[i]["name"])
file = files[selected]
url = course_link(file["url"])
if not url:
    st.warning("This certificate has no available file URL.")
    st.stop()
if file["type"] == "external":
    st.link_button("Open external certificate", url)
    st.caption("External certificates open at their original location.")
    st.stop()

try:
    data = download_certificate(url)
    extension = file["name"].rsplit(".", 1)[-1].lower()
    if extension == "pdf":
        st.pdf(data, height=750, alt="Training certificate")
    elif extension in {"png", "jpg", "jpeg"}:
        st.image(data, caption=file["name"], width=650)
    else:
        st.info("Preview is available for PDF, PNG and JPEG certificates.")
    st.download_button("Download certificate", data, file_name=file["name"])
except Exception as error:
    st.error(f"Unable to preview the certificate ({type(error).__name__}). Refresh the page to retry.")
