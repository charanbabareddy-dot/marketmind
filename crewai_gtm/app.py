"""
CHATBOT UI (Streamlit)
Run with:  uv run streamlit run app.py
The user types a business brief in the chat. The 4-agent flow runs and the
chatbot replies with the GTM strategy, the run metrics and the Google Doc link.
"""

import threading
from pathlib import Path

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from crewai_gtm.flow import run_flow

st.set_page_config(page_title="Market Research & GTM Planner", page_icon="📊", layout="wide")
st.title("📊 Multi-Agent Market Research & GTM Planner")
st.caption("Head Planner → Research Agent (MCP + SerpAPI) → Analyst Agent → Strategy Agent → Google Doc")

# Chat history is kept in the session so earlier answers stay on screen
if "messages" not in st.session_state:
    st.session_state.messages = [{
        "role": "assistant",
        "content": "Hi! Describe your product, target market and competitors, "
                   "and I will research the market and draft a go-to-market plan.",
    }]

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

brief = st.chat_input("Example: AI interview prep platform for engineering students in India. Competitors: Scaler, Simplilearn")

if brief:
    st.session_state.messages.append({"role": "user", "content": brief})
    with st.chat_message("user"):
        st.markdown(brief)

    with st.chat_message("assistant"):
        # Live progress: each agent step writes a line into this status box
        with st.status("Running the 4 agents...", expanded=True) as status:
            # CrewAI runs each agent step in a background thread. Streamlit only
            # allows UI updates from threads that carry its "script context",
            # so we attach the context to the worker thread before writing.
            ctx = get_script_run_ctx()

            def show_step(step):
                add_script_run_ctx(threading.current_thread(), ctx)
                status.write(f"▶ {step}")

            flow = run_flow(brief, on_step=show_step)
            status.update(label="Done", state="complete")

        s = flow.state
        m = s.metrics

        st.markdown("### Go-to-market strategy")
        st.markdown(s.strategy)

        st.markdown("### Run metrics")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Questions answered", f"{m['question_coverage_pct']}%")
        c2.metric("Top-tier sources", f"{m['top_tier_pct']}%")
        c3.metric("Latency", f"{m['latency_sec']} s")
        c4.metric("Cost", f"${m['cost_usd']}")

        if s.doc_url:
            st.markdown(f"📄 **Google Doc:** [{s.doc_url}]({s.doc_url})")

        with st.expander("Evidence (JSON with sources)"):
            st.json(s.evidence)
        with st.expander("Market and competitor analysis"):
            st.markdown(s.analysis)

        pdf = Path(s.run_dir) / "05_final_report.pdf"
        if pdf.exists():
            st.download_button("Download PDF", pdf.read_bytes(), file_name=pdf.name)

        reply = (f"Done. Strategy above. Questions answered: {m['question_coverage_pct']}%, "
                 f"top-tier sources: {m['top_tier_pct']}%, latency {m['latency_sec']} s, "
                 f"cost ${m['cost_usd']}." + (f" Google Doc: {s.doc_url}" if s.doc_url else ""))
        st.session_state.messages.append({"role": "assistant", "content": reply})