"""Calculate required training from the Notion directory and course catalogue."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from notionhelper import NotionHelper

COURSE_SOURCE = "43dfdfd6-8a97-809b-8a0b-000b5b17f1da"
RECORD_SOURCE = "43dfdfd6-8a97-802c-b1cc-000be19e8936"
STATUSES = ["Overdue", "Not completed", "Due soon", "Valid", "Review"]
COLUMNS = ["Staff", "Category", "Course", "Completed", "Next due", "Status", "Course ID", "Matching categories"]


def today_london() -> date:
    return datetime.now(ZoneInfo("Europe/London")).date()


def categories(value: object) -> set[str]:
    if not isinstance(value, str):
        return set()
    return {part.strip().casefold() for part in value.replace("\\|", "|").split("|") if part.strip()}


def page_id(value: object) -> str:
    return str(value).replace("-", "").casefold()


def relations(value: object) -> list[str]:
    return [page_id(item) for item in value] if isinstance(value, list) else []


def as_date(value: object) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def course_link(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        url = urlsplit(value)
        return value if url.scheme in {"http", "https"} and url.hostname else None
    except ValueError:
        return None


def renewal_date(completed: date, frequency: object) -> date | None:
    """Calculate a renewal date; zero means a one-off course."""
    years = pd.to_numeric(frequency, errors="coerce")
    if pd.isna(years) or not 0 <= years <= 100 or not float(years).is_integer():
        raise ValueError("Course frequency must be a whole number from 0 to 100.")
    return (pd.Timestamp(completed) + pd.DateOffset(years=int(years))).date() if years else None


def completion_properties(staff_id: str, course_id: str, staff_name: str, course_name: str,
                          completed: date, frequency: object) -> dict:
    due = renewal_date(completed, frequency)
    properties = {
        "Name": {"title": [{"text": {"content": f"{staff_name} — {course_name} — {completed.isoformat()}"[:2000]}}]},
        "staff_relation": {"relation": [{"id": staff_id}]},
        "course_relation": {"relation": [{"id": course_id}]},
        "completion_date": {"date": {"start": completed.isoformat()}},
    }
    if due:
        properties["next_due_date"] = {"date": {"start": due.isoformat()}}
    return properties


def has_completion(records: pd.DataFrame, staff_id: str, course_id: str, completed: date) -> bool:
    return any(
        page_id(staff_id) in relations(record.get("staff_relation"))
        and page_id(course_id) in relations(record.get("course_relation"))
        and as_date(record.get("completion_date")) == completed
        for record in records.to_dict("records")
    )


def course_reference(course: dict) -> str:
    return str(course["course_id"]) if pd.notna(course.get("course_id")) else course["notion_page_id"]


def calculate_training(staff: pd.DataFrame, courses: pd.DataFrame, records: pd.DataFrame,
                       today: date, due_days: int = 30, include_ids: bool = False) -> tuple[pd.DataFrame, list[str]]:
    """Return one row per required staff/course pair, including absent completions."""
    latest = {}
    for record in records.to_dict("records"):
        people = relations(record.get("staff_relation"))
        subjects = relations(record.get("course_relation"))
        completed = as_date(record.get("completion_date"))
        if len(people) != 1 or len(subjects) != 1 or not completed or completed > today:
            continue
        key = (people[0], subjects[0])
        if key not in latest or completed > latest[key][0]:
            latest[key] = (completed, as_date(record.get("next_due_date")))

    rows, missing_categories = [], []
    catalogue_categories = {category for course in courses.to_dict("records")
                            for category in categories(course.get("departments"))}
    active_names = Counter(str(p.get("Name") or "") for p in staff.to_dict("records") if p.get("Archive") is not True)
    for person in staff.to_dict("records"):
        if person.get("Archive") is True:
            continue
        name = person.get("Name") or "Unnamed employee"
        if active_names[name] > 1:
            name = f"{name} ({page_id(person['notion_page_id'])[:8]})"
        required_categories = categories(person.get("training_cat"))
        if not required_categories:
            missing_categories.append(name)
            continue
        unmatched = required_categories - catalogue_categories
        if unmatched:
            missing_categories.append(f"{name} — {', '.join(sorted(unmatched))}")
        for course in courses.to_dict("records"):
            matching = required_categories.intersection(categories(course.get("departments")))
            if not matching:
                continue
            key = (page_id(person["notion_page_id"]), page_id(course["notion_page_id"]))
            completed, recorded_due = latest.get(key, (None, None))
            frequency = pd.to_numeric(course.get("frequency"), errors="coerce")
            valid_frequency = pd.notna(frequency) and 0 <= frequency <= 100 and float(frequency).is_integer()
            due = None
            if not completed:
                status = "Not completed"
            elif not valid_frequency:
                status = "Review"
            elif frequency == 0:
                status = "Valid"
            else:
                due = recorded_due or (pd.Timestamp(completed) + pd.DateOffset(years=int(frequency))).date()
                if due < completed:
                    status = "Review"
                elif due < today:
                    status = "Overdue"
                elif due <= today + timedelta(days=due_days):
                    status = "Due soon"
                else:
                    status = "Valid"
            rows.append({
                "Staff": name, "Category": ", ".join(sorted(required_categories)),
                "Course": course.get("course_name") or "Unnamed course",
                "Completed": completed, "Next due": due, "Status": status,
                "Course ID": course_reference(course),
                "Matching categories": matching,
            })
            if include_ids:
                rows[-1].update({"Staff page ID": person["notion_page_id"], "Course page ID": course["notion_page_id"]})
    columns = COLUMNS + (["Staff page ID", "Course page ID"] if include_ids else [])
    return pd.DataFrame(rows, columns=columns), missing_categories


@st.cache_data(ttl=300, show_spinner="Loading training data from Notion…")
def load_training(token: str, staff_source: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    helper = NotionHelper(notion_token=token, max_retries=3, request_timeout=30.0)

    def load(source, columns, required):
        frame = helper.get_data_source_pages_as_dataframe(source, include_page_ids=True, columns=columns)
        if frame.empty:
            return pd.DataFrame(columns=columns + ["notion_page_id"])
        if not set(required).issubset(frame.columns):
            raise ValueError(f"Notion source is missing properties: {sorted(set(required) - set(frame.columns))}")
        return frame

    staff = load(staff_source, ["Name", "Email", "Archive", "training_cat"], ["Name", "Archive", "training_cat", "notion_page_id"])
    courses = load(COURSE_SOURCE, ["course_id", "course_name", "course_url", "time_to_complete_min", "departments", "frequency"],
                   ["course_name", "departments", "frequency", "notion_page_id"])
    records = load(RECORD_SOURCE, ["staff_relation", "course_relation", "completion_date", "next_due_date"],
                   ["staff_relation", "course_relation", "completion_date", "notion_page_id"])
    return staff, courses, records


def matrix_view(rows: pd.DataFrame) -> pd.DataFrame:
    if rows.empty:
        return pd.DataFrame()
    # Course IDs distinguish courses that share a name.
    data = rows.copy()
    duplicates = data[["Course", "Course ID"]].drop_duplicates()["Course"].duplicated(keep=False)
    repeated_names = set(data[["Course", "Course ID"]].drop_duplicates().loc[duplicates, "Course"])
    data["Course label"] = data.apply(
        lambda row: f"{row['Course']} ({row['Course ID']})" if row["Course"] in repeated_names else row["Course"], axis=1
    )
    return data.pivot_table(index=["Staff", "Category"], columns="Course label", values="Status",
                            aggfunc="first").fillna("—").reset_index().rename_axis(columns=None)
