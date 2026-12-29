from datetime import date

import streamlit as st
from notionhelper import NotionHelper

from certificate_extraction import (
    ExtractionError, check_response, confirmed_fields, extract_certificate, image_key, suggested_id,
)
from certificate_import_service import save_certificate
from training_ui import distinct_labels
from training_data import (
    as_date, categories,
    load_training, renewal_date, today_london,
)
from training_evidence import certificate_file
import requests

st.title(":shimmer[Scan Certificates]")
st.caption("Extract certificates, review unmatched details, then upload to Notion.")
app_secrets = st.secrets.get("app", {})


@st.cache_data(ttl=300, show_spinner="Loading OpenRouter models…")
def vision_models(api_key: str) -> list[str]:
    response = requests.get(
        "https://openrouter.ai/api/v1/models", headers={"Authorization": f"Bearer {api_key}"},
        timeout=8, allow_redirects=False,
    )
    check_response(response)
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ExtractionError("OpenRouter returned an invalid model catalogue.")
    models = []
    for entry in payload["data"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("architecture"), dict):
            continue
        inputs = entry["architecture"].get("input_modalities")
        identifier = entry.get("id")
        if isinstance(inputs, list) and "image" in inputs and isinstance(identifier, str) and identifier.strip():
            models.append(identifier.strip())
    if not models:
        raise ExtractionError("No OpenRouter vision models are available.")
    return models


with st.sidebar:
    provider = st.selectbox("Model provider", ["Local", "OpenRouter"])
    if provider == "OpenRouter":
        base_url = app_secrets.get("OPENROUTER_API_BASE_URL", "https://openrouter.ai/api/v1")
        api_key = app_secrets.get("OPENROUTER_API_KEY", "")
        model = ""
        if not api_key:
            st.error("Set OPENROUTER_API_KEY in Streamlit secrets.")
        else:
            try:
                model_list = vision_models(api_key)
            except ExtractionError as error:
                st.error(str(error))
            except (requests.RequestException, ValueError):
                st.error("Could not load OpenRouter models. Try again or select Local.")
            else:
                model = st.selectbox("Vision model", options=model_list, key="openrouter_model",
                                     icon=":material/router:") or ""
        consent = st.checkbox("Send certificate images to OpenRouter", help="Images may contain staff names and dates and will be processed externally.")
    else:
        base_url = app_secrets.get("CERTIFICATE_API_BASE_URL", "http://127.0.0.1:8000/v1")
        api_key = app_secrets.get("CERTIFICATE_API_KEY", "")
        model = st.text_input("Vision model", value=app_secrets.get("CERTIFICATE_MODEL", "Inkling-2-Mini-4bit"),
                              key="local_model")
        consent = True

uploads = st.file_uploader("Upload certificate images", type=["png", "jpg", "jpeg"],
                           accept_multiple_files=True, max_upload_size=20)
if not uploads:
    st.info("Upload one or more certificate images to begin.")
    st.stop()
if len(uploads) > 25:
    st.error("Please upload up to 25 images per batch.")
    st.stop()

files = {}
for upload in uploads:
    try:
        name, data = certificate_file(upload)
        files.setdefault(image_key(data), (name, data))
    except ValueError as error:
        st.error(f"{upload.name} · {error}")

if not files:
    st.stop()
if "certificate_batch" not in st.session_state:
    st.session_state.certificate_batch = {}
batch = st.session_state.certificate_batch

try:
    secrets = st.secrets["app"]
    token = secrets["NOTION_TOKEN"]
    staff, courses, records = load_training(token, secrets["NOTION_DATA_SOURCE_ID"])
except Exception as error:
    st.error(f"Unable to load Notion options ({type(error).__name__}).")
    st.stop()

people = {
    row["notion_page_id"]: row for row in staff.to_dict("records") if row.get("Archive") is not True
}
subjects = {row["notion_page_id"]: row for row in courses.to_dict("records")}
if not people or not subjects:
    st.error("Active staff and courses are required in Notion.")
    st.stop()
person_labels = {
    key: f"{row.get('Name') or 'Unnamed staff'} · {row.get('training_cat') or 'No category'}"
    for key, row in people.items()
}
course_labels = {key: row.get("course_name") or "Unnamed course" for key, row in subjects.items()}

st.info("Exact staff and course matches with a valid date will be ready to upload. Other certificates require review.")
if st.button("Extract pending certificates", type="primary",
             disabled=not model.strip() or not consent or (provider == "OpenRouter" and not api_key)):
    pending = [key for key in files if key not in batch or batch[key]["state"] == "error"]
    progress = st.progress(0, text="Extracting certificates…")
    for number, key in enumerate(pending, 1):
        try:
            fields = extract_certificate(files[key][1], model.strip(), base_url, api_key, provider)
        except Exception as error:
            detail = str(error) if isinstance(error, ExtractionError) else type(error).__name__
            batch[key] = {"state": "error", "error": detail, "provider": provider}
        else:
            item = batch[key] = {"state": "review", "fields": fields, "provider": provider}
            matched = confirmed_fields(fields, people, subjects, today_london())
            if matched:
                item["state"] = "ready"
        progress.progress(number / len(pending), text=f"Processed {number} of {len(pending)}")
    progress.empty()
    load_training.clear()

processed = [key for key in files if key in batch]
if not processed:
    st.stop()
st.caption(" · ".join(
    f"{state.title()} {sum(batch[key]['state'] == state for key in processed)}"
    for state in ["ready", "review", "saved", "duplicate", "skipped", "error", "attachment pending", "check Notion"]
))
with st.expander("Batch results", expanded=True):
    st.dataframe([{
        "File": files[key][0], "Provider": batch[key].get("provider", ""),
        "Result": batch[key]["state"], "Details": batch[key].get("error", ""),
        "Extracted course": batch[key].get("fields", {}).get("course"),
        "Extracted staff": batch[key].get("fields", {}).get("staff_name"),
        "Extracted date": batch[key].get("fields", {}).get("completion_date"),
    } for key in processed], hide_index=True)

def upload_batch(keys, existing_only=False):
    notice = st.empty()
    helper = NotionHelper(notion_token=token, max_retries=0, request_timeout=30)
    for key in keys:
        matched = (batch[key].get("confirmed") if existing_only else
                   confirmed_fields(batch[key]["fields"], people, subjects, today_london()))
        if not matched or matched[0] not in people or matched[1] not in subjects:
            batch[key]["error"] = "Confirm the staff member, course and date again before uploading."
            batch[key]["state"] = "review"
            continue
        person, course, completed = matched
        batch[key]["confirmed"] = matched
        notice.info(f"Uploading {files[key][0]} to Notion…")
        batch[key].pop("error", None)
        batch[key].update(save_certificate(
            helper, person, course, completed, people[person]["Name"], course_labels[course],
            subjects[course].get("frequency"), *files[key], existing_only=existing_only,
            expected_id=batch[key].get("record_id"),
        ))
    load_training.clear()
    st.rerun()

ready = [key for key in processed if batch[key]["state"] == "ready"]
if ready and st.button(f"Upload to Notion ({len(ready)})", type="primary"):
    upload_batch(ready)

saved = [key for key in processed if batch[key]["state"] == "saved" and batch[key].get("fields")]
if saved and st.button("Upload missing evidence to Notion",
                       help="Checks existing records and attaches certificates only where evidence is missing."):
    upload_batch(saved, existing_only=True)
duplicates = [key for key in processed if batch[key]["state"] == "duplicate" and batch[key].get("fields")]
if duplicates and st.button("Retry duplicate evidence attachments"):
    upload_batch(duplicates, existing_only=True)
reviewable = [key for key in processed if batch[key]["state"] in {"review", "attachment pending", "check Notion", "error"}]
if not reviewable:
    if not ready:
        st.success("No certificates remain in the review queue.")
    st.stop()

key = st.selectbox("Certificate to review", reviewable,
                   format_func=lambda k: f"{files[k][0]} · {batch[k]['state']}")
name, data = files[key]
item = batch[key]
st.image(data, caption=name)

if item["state"] == "error":
    st.error(f"Extraction failed · {item['error']}")
    if st.button("Skip this certificate"):
        item["state"] = "skipped"
        st.rerun()
    st.stop()

if item["state"] == "check Notion":
    st.warning("Record creation could not be confirmed. Check Notion for this completion before allowing another attempt.")
    if st.button("I checked Notion and no record was created"):
        item["state"] = "review"
        st.rerun()
    if st.button("Mark as skipped"):
        item["state"] = "skipped"
        st.rerun()
    st.stop()

if item["state"] == "attachment pending":
    if item.get("error"):
        st.caption(item["error"])
    st.warning("The training record was created, but the certificate attachment could not be confirmed. Check Notion before retrying.")
    st.link_button("Open training record", f"https://app.notion.com/{item['record_id']}")
    if st.button("Retry attachment"):
        upload_batch([key], existing_only=True)
    if st.button("Attachment already present or no further upload needed"):
        item["state"] = "saved"
        load_training.clear()
        st.rerun()
    st.stop()

fields = item["fields"]
st.subheader("Review extracted details")
if st.button("Re-extract this certificate"):
    del batch[key]
    for widget_key in (f"person_{key}", f"course_{key}", f"date_{key}"):
        st.session_state.pop(widget_key, None)
    st.rerun()
if item.get("error"):
    st.warning(item["error"])
else:
    st.info("Review is required when staff, course or date cannot be matched uniquely.")
st.write({ "Staff name": fields.get("staff_name"), "Course": fields.get("course"),
           "Completion date": fields.get("completion_date") })
person_display = distinct_labels(person_labels)
course_display = distinct_labels(course_labels)
person_options = sorted(people, key=person_display.__getitem__)
course_options = sorted(subjects, key=course_display.__getitem__)
person = suggested_id(fields.get("staff_name"), person_labels)
course = suggested_id(fields.get("course"), course_labels)
if item.get("confirmed"):
    person, course, _ = item["confirmed"]
    person = person if person in people else None
    course = course if course in subjects else None
person = st.selectbox("Confirm staff member", person_options, index=person_options.index(person) if person else None,
                      format_func=person_display.__getitem__, key=f"person_{key}")
course = st.selectbox("Confirm course", course_options, index=course_options.index(course) if course else None,
                      format_func=course_display.__getitem__, key=f"course_{key}")
suggested_date = as_date(fields.get("completion_date"))
if suggested_date and not date(1900, 1, 1) <= suggested_date <= today_london():
    suggested_date = None
if item.get("confirmed"):
    suggested_date = item["confirmed"][2]
completed = st.date_input("Confirm completion date", value=suggested_date,
                          min_value=date(1900, 1, 1), max_value=today_london(), key=f"date_{key}")

valid = bool(person and course and completed)
if valid:
    try:
        due = renewal_date(completed, subjects[course].get("frequency"))
    except ValueError as error:
        st.error(str(error))
        valid = False
    else:
        st.caption(f"Next due · {due.strftime('%d/%m/%Y') if due else 'One-off, no expiry'}")
    if not categories(people[person].get("training_cat")).intersection(categories(subjects[course].get("departments"))):
        st.warning("This course is outside the selected staff member's training category. Verify the selection.")

if st.button("Confirm and save to Notion", type="primary", disabled=not valid):
    st.info("Uploading the confirmed certificate to Notion…")
    helper = NotionHelper(notion_token=token, max_retries=0, request_timeout=30)
    item.pop("error", None)
    item["confirmed"] = (person, course, completed)
    item.pop("record_id", None)
    item.update(save_certificate(
        helper, person, course, completed, people[person].get("Name") or "Staff",
        course_labels[course], subjects[course].get("frequency"), name, data,
    ))
    if item["state"] == "review":
        st.error(item["error"])
    elif item["state"] == "duplicate":
        st.warning(item.get("error", "This completion already exists in Notion. Check the existing record."))
    else:
        load_training.clear()
        st.rerun()

if st.button("Skip this certificate"):
    item["state"] = "skipped"
    st.rerun()
