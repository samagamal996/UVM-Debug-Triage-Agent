"""
Streamlit front-end for the UVM Debug Triage Agent.

Lets a user upload or paste a UVM regression log, run the triage agent,
inspect its tool-call reasoning trace, view the structured root-cause
report, and ask grounded follow-up questions about it.
"""

import io
import contextlib

import streamlit as st

from src.log_parser import parse_log
from src.agent import run_triage_agent
from src.qa import QASession

st.set_page_config(page_title="UVM Debug Triage Agent", layout="wide")
st.title("UVM Debug Triage Agent")
st.caption(
    "Upload or paste a UVM simulation log. The agent investigates failing "
    "assertions, clusters cascading failures under a likely root cause, "
    "and produces a structured triage report."
)

# --- Session state setup ---------------------------------------------------
for key, default in {
    "report": None,
    "failures": None,
    "reasoning_trace": "",
    "qa_session": None,
    "chat_history": [],
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# --- 1. Log input ------------------------------------------------------------
st.subheader("1. Provide a log")

col1, col2 = st.columns([3, 1])
with col1:
    uploaded_file = st.file_uploader("Upload a UVM log (.txt/.log)", type=["txt", "log"])
with col2:
    st.write("")
    st.write("")
    use_sample = st.button("Use sample log")

pasted_log = st.text_area(
    "...or paste log text directly",
    height=200,
    placeholder="UVM_ERROR ... @ 1200: uvm_test_top.tb.dut.u_fifo.u_ctrl [ASSERT] ...",
)

log_text = None
log_source = None
if uploaded_file is not None:
    log_text = uploaded_file.read().decode("utf-8", errors="replace")
    log_source = f"uploaded file: {uploaded_file.name}"
elif use_sample:
    try:
        with open("data/synthetic_log.txt", "r") as f:
            log_text = f.read()
        log_source = "data/synthetic_log.txt"
    except FileNotFoundError:
        st.error("data/synthetic_log.txt not found - run this app from the project root.")
elif pasted_log.strip():
    log_text = pasted_log
    log_source = "pasted text"

if log_text:
    st.caption(f"Using log from: {log_source}")

# --- 2. Run triage -----------------------------------------------------------
st.subheader("2. Run triage")

run_clicked = st.button("Run Triage", type="primary", disabled=log_text is None)

if run_clicked and log_text:
    failures = parse_log(log_text)

    if not failures:
        st.warning(
            "No UVM_ERROR/UVM_FATAL lines matched in this log. Check the "
            "log format, or see src/log_parser.py for the expected pattern."
        )
    else:
        st.session_state.failures = failures

        trace_buffer = io.StringIO()
        try:
            with st.spinner(f"Investigating {len(failures)} failure(s)..."):
                with contextlib.redirect_stdout(trace_buffer):
                    report = run_triage_agent(failures, verbose=True)
        except Exception as e:
            st.session_state.reasoning_trace = trace_buffer.getvalue()
            st.error(f"Triage agent failed: {e}")
            if st.session_state.reasoning_trace:
                with st.expander("Partial reasoning trace before failure"):
                    st.code(st.session_state.reasoning_trace, language="text")
        else:
            st.session_state.report = report
            st.session_state.reasoning_trace = trace_buffer.getvalue()
            st.session_state.qa_session = QASession(report, failures)
            st.session_state.chat_history = []
            st.success("Triage complete.")

# --- Parsed failures preview --------------------------------------------------
if st.session_state.failures:
    with st.expander(f"Parsed failures ({len(st.session_state.failures)})"):
        for f in st.session_state.failures:
            st.markdown(
                f"**{f.id}** &nbsp; `t={f.timestamp}ns` &nbsp; `{f.severity}` "
                f"&nbsp; `{f.component_path}`\n\n> {f.message}"
            )

# --- Agent reasoning trace -----------------------------------------------------
if st.session_state.reasoning_trace:
    with st.expander("Agent reasoning trace (tool calls)"):
        st.code(st.session_state.reasoning_trace, language="text")

# --- 3. Triage report ------------------------------------------------------------
if st.session_state.report:
    report = st.session_state.report
    st.subheader("3. Triage report")

    m1, m2, m3 = st.columns(3)
    m1.metric("Failures parsed", report.total_failures_parsed)
    m2.metric("Clusters found", len(report.clusters))
    m3.metric("Unclustered", len(report.unclustered_failure_ids))

    for i, cluster in enumerate(report.clusters, start=1):
        with st.container(border=True):
            st.markdown(f"### Cluster {i}: {cluster.likely_root_cause}")

            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(
                    f"**Primary failure:** `{cluster.primary_failure_id}`  \n"
                    f"**Related failures:** "
                    + (
                        ", ".join(f"`{fid}`" for fid in cluster.related_failure_ids)
                        if cluster.related_failure_ids
                        else "None"
                    )
                    + f"  \n**Suggested fix location:** `{cluster.suggested_fix_location}`"
                )
            with c2:
                st.metric("Confidence", f"{cluster.confidence:.0%}")

            st.progress(cluster.confidence)
            st.markdown(f"**Reasoning:** {cluster.reasoning}")

            if cluster.supporting_spec_context:
                with st.expander("Supporting spec context"):
                    st.text(cluster.supporting_spec_context)

    if report.unclustered_failure_ids:
        st.markdown(
            "**Unclustered failures:** "
            + ", ".join(f"`{fid}`" for fid in report.unclustered_failure_ids)
        )

    # --- 4. Follow-up Q&A --------------------------------------------------------
    st.subheader("4. Ask follow-up questions")

    for role, text in st.session_state.chat_history:
        with st.chat_message(role):
            st.markdown(text)

    question = st.chat_input("Ask about this report, e.g. 'why was F3 flagged?'")
    if question:
        st.session_state.chat_history.append(("user", question))
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                answer = st.session_state.qa_session.ask(question)
            st.markdown(answer)
        st.session_state.chat_history.append(("assistant", answer))
else:
    st.info("Run triage on a log above to see the report and ask questions.")