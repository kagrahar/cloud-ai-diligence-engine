from pathlib import Path

import streamlit as st

from diligence.infrastructure.fixtures import storage_workload
from diligence.reporting.memo import DiligenceMemo, export_docx, export_markdown


st.set_page_config(page_title="Cloud & AI Diligence", layout="wide")
st.title("Cloud & AI Infrastructure Due Diligence")

workload = storage_workload()
case_id = f"case-{workload.workload_id}"
case_version = "m7-v1"

with st.sidebar:
    st.header("Case")
    selected = st.selectbox(
        "Synthetic workload",
        ["storage-aws-migration", "gpu-inference", "regional-dr-conflict"],
    )
    st.caption("Synthetic workload data only")

st.markdown("### Draft status")
st.info("DRAFT - no vendor, budget, or provisioning decision is authorized")

col1, col2 = st.columns(2)
with col1:
    st.subheader("Requirements")
    st.metric("Sustained IOPS", "6000")
    st.metric("Throughput", "250 MiB/s")
    st.metric("Storage", "8192 GiB")

with col2:
    st.subheader("Evidence")
    st.code("ev-gp3-synthetic")
    st.caption("Labeled synthetic gp3 baseline: 3000 IOPS and 125 MiB/s")

st.subheader("Three-scenario comparison")
st.table(
    {
        "Profile": ["Cost optimized", "Performance maximized", "Balanced resilience"],
        "Monthly synthetic TCO": ["675.36 USD", "690.36 USD", "695.36 USD"],
        "Status": ["Draft", "Draft", "Draft"],
    }
)

st.subheader("Open issues")
st.warning("Approved evidence snapshot and live pricing are missing")

memo = DiligenceMemo(
    case_id=case_id,
    case_version=case_version,
    status="draft",
    executive_summary="Synthetic storage migration review for the M7 vertical slice.",
    requirements=("6000 IOPS", "250 MiB/s", "8192 GiB"),
    findings=("Additional gp3 IOPS: 3000 [ev-gp3-synthetic]",),
    assumptions=("Synthetic pricing fixture only",),
    limitations=("No live vendor evidence", "No approval or provisioning authority"),
    alternatives=("Cost optimized", "Performance maximized", "Balanced resilience"),
    open_issues=("approved evidence snapshot", "live pricing", "human budget approval"),
    reviewer_disposition="pending",
)

st.subheader("Exports")
output_dir = Path(".data/m7")
output_dir.mkdir(parents=True, exist_ok=True)
markdown_path = export_markdown(memo, output_dir / "memo.md")
docx_path = export_docx(memo, output_dir / "memo.docx")

col3, col4 = st.columns(2)
with col3:
    st.download_button(
        "Download Markdown",
        markdown_path.read_bytes(),
        file_name="diligence-memo.md",
        mime="text/markdown",
    )
with col4:
    st.download_button(
        "Download DOCX",
        docx_path.read_bytes(),
        file_name="diligence-memo.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

st.subheader("Human review")
st.caption("The UI cannot synthesize approval. It only captures a scoped review request.")
if st.button("Request human review"):
    st.session_state["human_review_requested"] = True
if st.session_state.get("human_review_requested"):
    st.warning("Human review required. Approved vendor/budget/design authority remains external.")
