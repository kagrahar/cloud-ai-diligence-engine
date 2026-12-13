from pathlib import Path

import streamlit as st

from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = Path("data/evidence/checkpoint31/aws-gp3-evidence.json")


@st.cache_resource
def get_retriever():
    return Checkpoint31Retriever(CORPUS)


st.title("Checkpoint 3.1 - gp3 Evidence Verification")
st.caption("AWS public-source retrieval, synthetic workload, and deterministic sizing verification")

workload_type = st.text_input("Storage type", "gp3")
required_iops = st.number_input("Required sustained IOPS", min_value=0, value=6000, step=100)
required_throughput = st.number_input("Required throughput (MiB/s)", min_value=0, value=250, step=25)
retrieval_enabled = st.toggle("Retrieval ON", value=True)
query = st.text_input(
    "Retrieval query",
    "What disk operation capacity and data transfer rate are included without provisioning additional storage performance?",
)
remove_primary = st.checkbox("Temporarily remove authoritative gp3 baseline passages", value=False)

retriever = get_retriever()
removed = (
    ("aws-gp3-iops-1", "aws-gp3-throughput-1")
    if remove_primary
    else ()
)

trace = retriever.assess(
    query,
    retrieval_enabled=retrieval_enabled,
    evidence_removed=removed,
)

st.markdown("### Execution")
left, right = st.columns(2)
left.metric("Retrieval", "ON" if retrieval_enabled else "OFF")
right.metric("Duration", f"{trace.duration_ms} ms")

st.markdown("### Ranked Retrieved Passages")
if not trace.ranked:
    st.warning("No passages passed into the agent context.")
else:
    rows = []
    for item in trace.ranked:
        rows.append({
            "Evidence ID": item.chunk.chunk_id,
            "Tier": item.chunk.source_tier,
            "SKU": item.chunk.sku or "-",
            "Dense cosine": round(item.dense_score, 6),
            "BM25": round(item.bm25_score, 6),
            "RRF": round(item.rrf_score, 6),
            "Accepted": item.accepted,
            "Rejected because": item.rejection_reason or "-",
            "Source URL": item.chunk.source_url,
            "Section": item.chunk.section,
        })
    st.dataframe(rows, use_container_width=True)

st.markdown("### Retrieved Passage Details")
for item in trace.ranked:
    if item.accepted:
        with st.expander(item.chunk.chunk_id):
            st.write(item.chunk.excerpt)
            st.caption(item.chunk.source_url)

st.markdown("### Deterministic Calculation")
if trace.additional_iops is not None:
    c1, c2 = st.columns(2)
    c1.metric("Additional IOPS", trace.additional_iops)
    c2.metric("Additional throughput", f"{trace.additional_throughput} MiB/s")
else:
    st.warning("Additional sizing is not approved: verified baseline evidence is incomplete.")

st.markdown("### Grounded Recommendation")
if trace.response_status == "conditional":
    st.success(trace.response)
else:
    st.error(trace.response)

st.caption("Actual runtime data - no model credentials or live provider API are required for this offline demonstration.")
