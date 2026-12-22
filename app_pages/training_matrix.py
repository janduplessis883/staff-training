import streamlit as st

from training_data import matrix_view
from training_ui import COLOURS, filter_training, style_status, training_view_data

st.title("Mandatory training matrix")
st.caption("Staff are shown against required courses. A dash means the course is not required for that category.")
rows = filter_training(training_view_data())
st.caption(" · ".join(COLOURS))
matrix = matrix_view(rows)
if matrix.empty:
    st.info("No training items match these filters.")
else:
    course_columns = list(matrix.columns[2:])
    st.dataframe(
        matrix.style.map(style_status, subset=course_columns),
        hide_index=True, width="stretch", height=600,
        alt="Training status for each staff member and required course.",
        column_config={"Staff": st.column_config.TextColumn(pinned=True)},
    )
