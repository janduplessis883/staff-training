"""Import dated TeamNet completions into Notion. Dry run unless --apply is given."""
from __future__ import annotations

import argparse
import calendar
import csv
import re
import tomllib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from notionhelper import NotionHelper

STAFF_SOURCE = "1fbfdfd6-8a97-81de-89c3-000b5ae5d441"
COURSE_SOURCE = "43dfdfd6-8a97-809b-8a0b-000b5b17f1da"
RECORD_SOURCE = "43dfdfd6-8a97-802c-b1cc-000be19e8936"
REQUIRED = {"Course Name", "User First Name", "User Last Name", "Last Attended", "Next Due"}


def normalise(value: str) -> str:
    return " ".join(value.casefold().split())


def parse_date(value: str) -> str | None:
    if not value.strip():
        return None
    return datetime.strptime(value.strip(), "%d/%m/%Y").date().isoformat()


def add_years(iso_date: str, years: int) -> str:
    day = datetime.fromisoformat(iso_date).date()
    year = day.year + years
    return day.replace(year=year, day=min(day.day, calendar.monthrange(year, day.month)[1])).isoformat()


def index_by_name(rows: list[dict], field: str) -> dict[str, list[dict]]:
    index = defaultdict(list)
    for row in rows:
        name = row.get(field)
        if isinstance(name, str) and name.strip():
            index[normalise(name)].append(row)
    return index


def relation_ids(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).replace("-", "").lower() for item in value if item]


def plan_import(rows: list[dict], staff: list[dict], courses: list[dict], existing: list[dict]):
    people = index_by_name(staff, "Name")
    catalogue = index_by_name(courses, "course_name")
    seen = set()
    for record in existing:
        staff_ids = relation_ids(record.get("staff_relation"))
        course_ids = relation_ids(record.get("course_relation"))
        completed = record.get("completion_date")
        if len(staff_ids) == len(course_ids) == 1 and isinstance(completed, str) and completed:
            seen.add((staff_ids[0], course_ids[0], completed[:10]))
    planned, review = [], []
    for line, row in enumerate(rows, start=2):
        name = f"{row['User First Name']} {row['User Last Name']}".strip()
        course_name = row["Course Name"].strip()

        def flag(reason):
            review.append({"CSV line": line, "Staff": name, "Course": course_name, "Reason": reason})

        matches = people.get(normalise(name), [])
        course_matches = catalogue.get(normalise(course_name), [])
        if len(matches) != 1:
            flag("Staff not found or ambiguous")
            continue
        if matches[0].get("Archive") is True:
            flag("Staff archived")
            continue
        if len(course_matches) != 1:
            flag("Course not found or ambiguous")
            continue
        try:
            completed = parse_date(row["Last Attended"])
            due = parse_date(row["Next Due"])
        except ValueError:
            flag("Invalid date")
            continue
        if not completed:
            flag("No completion date")
            continue
        course = course_matches[0]
        try:
            frequency = float(course.get("frequency"))
        except (TypeError, ValueError):
            frequency = -1
        if not frequency.is_integer() or frequency < 0 or frequency > 100:
            flag("Missing or invalid course frequency")
            continue
        frequency = int(float(frequency))
        if frequency == 0:
            due = None
        elif not due:
            due = add_years(completed, frequency)
        if due and due < completed:
            flag("Due date precedes completion")
            continue
        staff_id, course_id = matches[0]["notion_page_id"], course["notion_page_id"]
        key = (staff_id.replace("-", "").lower(), course_id.replace("-", "").lower(), completed)
        if key in seen:
            flag("Duplicate completion")
            continue
        seen.add(key)
        properties = {
            "Name": {"title": [{"text": {"content": f"{name} — {course_name} — {completed}"[:2000]}}]},
            "staff_relation": {"relation": [{"id": staff_id}]},
            "course_relation": {"relation": [{"id": course_id}]},
            "completion_date": {"date": {"start": completed}},
        }
        if due:
            properties["next_due_date"] = {"date": {"start": due}}
        planned.append(properties)
    return planned, review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=Path("history_list.csv"))
    parser.add_argument("--secrets", type=Path, default=Path(".streamlit/secrets.toml"))
    parser.add_argument("--report", type=Path, help="Write skipped rows to a local CSV containing staff names")
    parser.add_argument("--apply", action="store_true", help="Create the planned Notion records")
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not REQUIRED.issubset(reader.fieldnames or []):
            parser.error(f"CSV missing columns: {sorted(REQUIRED - set(reader.fieldnames or []))}")
        rows = list(reader)
    with args.secrets.open("rb") as handle:
        token = tomllib.load(handle)["app"]["NOTION_TOKEN"]
    helper = NotionHelper(notion_token=token, max_retries=3, request_timeout=30.0)

    def load(source, columns):
        frame = helper.get_data_source_pages_as_dataframe(source, include_page_ids=True, columns=columns)
        return frame.to_dict("records")

    staff = load(STAFF_SOURCE, ["Name", "Archive"])
    courses = load(COURSE_SOURCE, ["course_name", "frequency"])
    existing = load(RECORD_SOURCE, ["staff_relation", "course_relation", "completion_date"])
    planned, review = plan_import(rows, staff, courses, existing)
    print(f"CSV rows: {len(rows)} | Ready: {len(planned)} | Skipped: {len(review)}")
    for reason, count in Counter(item["Reason"] for item in review).items():
        print(f"  {reason}: {count}")
    if args.report:
        with args.report.open("x", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["CSV line", "Staff", "Course", "Reason"])
            writer.writeheader()
            writer.writerows(review)
    if not args.apply:
        print("Dry run only. Use --apply to create records.")
        return
    for number, properties in enumerate(planned, start=1):
        helper.new_page_to_data_source(RECORD_SOURCE, page_properties=properties)
        print(f"Created {number}/{len(planned)}", flush=True)


if __name__ == "__main__":
    main()
