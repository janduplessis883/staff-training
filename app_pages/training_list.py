import streamlit as st

from training_data import STATUSES
from training_ui import filter_training, style_status, training_view_data

st.title("Mandatory training list")
st.caption("Each row is a required course for an active staff member. Missing completion records appear as Not completed.")
rows = training_view_data()
filtered = filter_training(rows, include_status=True)
metrics = st.columns(5)
for column, label, value in zip(
    metrics, ["Required items", "Overdue", "Not completed", "Due soon"],
    [len(filtered), *(int(filtered["Status"].eq(status).sum()) for status in STATUSES[:3])],
):
    column.metric(label, value)
completed = int(filtered["Status"].isin(["Valid", "Due soon"]).sum())
metrics[4].metric(
    "Training completion", f"{completed / len(filtered):.1%}" if len(filtered) else "—",
    help="Valid and due-soon items divided by required items in the current filtered view.",
)

if filtered.empty:
    st.info("No training items match these filters.")
else:
    display = filtered.drop(columns=["Course ID"]).sort_values(["Staff", "Course"])
    st.dataframe(
        display.style.map(style_status, subset=["Status"]),
        hide_index=True, width="stretch", height=600,
        alt="Required training by staff member, with completion and renewal status.",
        column_config={
            "Completed": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Next due": st.column_config.DateColumn(format="DD/MM/YYYY"),
        },
    )
