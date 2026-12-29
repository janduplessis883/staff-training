"""Save a reviewed certificate without creating duplicate training records."""
from training_data import RECORD_SOURCE, as_date, completion_properties, page_id, relations
from training_evidence import attach_certificate, evidence_files


def save_certificate(helper, person, course, completed, person_name, course_name, frequency, filename, data,
                     existing_only=False, expected_id=None):
    try:
        properties = completion_properties(person, course, person_name, course_name, completed, frequency)
        fresh = helper.get_data_source_pages_as_dataframe(
            RECORD_SOURCE, columns=["staff_relation", "course_relation", "completion_date"]
        )
    except Exception as error:
        return {"state": "review", "error": f"Could not validate the record ({type(error).__name__})."}
    matches = [
        row for row in fresh.to_dict("records")
        if page_id(person) in relations(row.get("staff_relation"))
        and page_id(course) in relations(row.get("course_relation"))
        and as_date(row.get("completion_date")) == completed and row.get("notion_page_id")
    ]
    if expected_id:
        matches = [row for row in matches if page_id(row["notion_page_id"]) == page_id(expected_id)]
        if not matches:
            return {"state": "review", "error": "The original record no longer matches. Check Notion."}
    if len(matches) > 1:
        return {"state": "duplicate", "error": "Multiple matching records exist. Check Notion."}
    if matches:
        match = matches[0]
        if len(relations(match["staff_relation"])) != 1 or len(relations(match["course_relation"])) != 1:
            return {"state": "review", "error": "The record links multiple staff or courses. Check Notion."}
        record_id = match["notion_page_id"]
        try:
            page = helper.get_page(record_id, expand_child_pages=False)
            if "evidence" not in page.get("properties", {}):
                raise ValueError("Evidence property unavailable")
            if evidence_files(page):
                return {"state": "duplicate", "record_id": record_id,
                        "error": "The matching record already has evidence."}
        except Exception as error:
            return {"state": "review", "error": f"Could not check existing evidence ({type(error).__name__})."}
    else:
        if existing_only:
            return {"state": "review", "error": "No matching Notion record was found. Review before uploading."}
        try:
            record_id = helper.new_page_to_data_source(RECORD_SOURCE, page_properties=properties)["id"]
        except Exception as error:
            return {"state": "check Notion", "error": f"Record creation could not be confirmed ({type(error).__name__})."}
    try:
        attach_certificate(helper, record_id, filename, data)
    except Exception as error:
        return {"state": "attachment pending", "record_id": record_id,
                "error": f"Evidence attachment could not be confirmed ({type(error).__name__})."}
    return {"state": "saved", "record_id": record_id}
