"""Shared controls and formatting for the training views."""
from collections import Counter

import streamlit as st

from training_data import STATUSES, calculate_training, load_training, today_london

COLOURS = {
    "Overdue": "background-color: #ae4f4d; color: #ffffff",
    "Not completed": "background-color: #f0e8d2; color: #322b1c",
    "Due soon": "background-color: #e98f4f; color: #32200f",
    "Valid": "background-color: #aec867; color: #10200d",
    "Review": "background-color: #e2d8f5; color: #39225e",
}


def show_category_gaps(missing):
    if missing:
        st.warning(f"Training coverage is incomplete for {len(missing)} active staff member(s).")
        with st.expander("Staff with missing or unmatched training categories"):
            st.caption("Names without a category have none assigned. Listed categories match no courses.")
            for entry in sorted(missing):
                st.text(entry)


def training_view_data():
    with st.sidebar:
        st.header("Training filters")
        due_days = st.number_input("Due soon within (days)", min_value=0, max_value=365, value=30)
        if st.button("Refresh from Notion"):
            load_training.clear()
    try:
        secrets = st.secrets["app"]
        staff, courses, records = load_training(secrets["NOTION_TOKEN"], secrets["NOTION_DATA_SOURCE_ID"])
    except Exception as error:
        st.error(f"Unable to load training data from Notion ({type(error).__name__}). Check the connection and source settings.")
        st.stop()
    if staff.empty or courses.empty:
        st.warning("The staff directory or course catalogue is empty.")
        st.stop()
    rows, missing = calculate_training(staff, courses, records, today_london(), int(due_days))
    show_category_gaps(missing)
    if rows.empty:
        st.info("No required training pairs were found. Check employee training_cat and course departments.")
        st.stop()
    return rows


def filter_training(rows, include_status=False):
    with st.sidebar:
        options = sorted({category for matches in rows["Matching categories"] for category in matches})
        categories = st.multiselect("Training categories", options)
        staff = st.multiselect("Staff members", sorted(rows["Staff"].unique()))
        courses = st.multiselect("Courses", sorted(rows["Course"].unique()))
        statuses = st.multiselect("Status", STATUSES) if include_status else []
    if categories:
        selected_categories = set(categories)
        rows = rows[rows["Matching categories"].map(lambda matches: not matches.isdisjoint(selected_categories))]
    for column, selected in [("Staff", staff), ("Course", courses), ("Status", statuses)]:
        if selected:
            rows = rows[rows[column].isin(selected)]
    return rows.drop(columns=["Matching categories"])


def style_status(value):
    return COLOURS.get(value, "")


def distinct_labels(labels: dict[str, str]) -> dict[str, str]:
    """Disambiguate identical choices without changing the underlying names."""
    counts = Counter(labels.values())
    short = Counter((label, key[-8:]) for key, label in labels.items())
    result = {}
    for key, label in labels.items():
        if counts[label] > 1:
            suffix = key[-8:] if short[label, key[-8:]] == 1 else key
            label = f"{label} ({suffix})"
        result[key] = label
    return result
