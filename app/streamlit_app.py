"""FlowSentinel web UI. Run from the repo root: streamlit run app/streamlit_app.py"""
from pathlib import Path

import streamlit as st

from flowsentinel import service

st.set_page_config(page_title="FlowSentinel", layout="wide")
st.title("FlowSentinel")
st.caption("Predict integration flow failures before they reach production")


@st.cache_resource(show_spinner="Loading models...")
def load():
    return service.get_agent()


load()
review_tab, ask_tab = st.tabs(["Review a flow", "Ask the knowledge base"])

with review_tab:
    examples = sorted(Path("examples").glob("*.xml"))
    uploaded = st.file_uploader("Mule XML file", type=["xml"])
    choice = st.selectbox("...or try an example", ["(none)"] + [p.name for p in examples])
    pasted = st.text_area("...or paste the XML", height=150)

    name, xml = "pasted.xml", pasted
    if uploaded is not None:
        name, xml = uploaded.name, uploaded.getvalue().decode("utf-8", errors="replace")
    elif choice != "(none)":
        name, xml = choice, (Path("examples") / choice).read_text(encoding="utf-8")

    if st.button("Review", type="primary", disabled=not xml.strip()):
        try:
            with st.spinner("Analysing, fixing and verifying..."):
                st.session_state["result"] = service.review_xml(xml, name=name)
        except service.BadXML as exc:
            st.session_state.pop("result", None)
            st.error(str(exc))

    result = st.session_state.get("result")
    if result:
        report = result["report"]
        status = report["status"]
        (st.success if status in ("clean", "fixed") else st.warning)(f"Status: {status}")
        c1, c2, c3 = st.columns(3)
        c1.metric("Risk score", report["risk"])
        c2.metric("Issues found", len(report["found"]))
        c3.metric("Fix rounds", report["rounds"])
        st.markdown(result["markdown"])
        if result["patched_xml"]:
            st.subheader("What changed")
            st.code(result["diff"], language="diff")
            st.download_button("Download patched XML", result["patched_xml"],
                               file_name="patched_flow.xml", mime="application/xml")

with ask_tab:
    query = st.text_input("Describe a symptom in plain words",
                          placeholder="messages keep coming back from the queue")
    if query.strip():
        for hit in service.ask(query, k=3):
            st.markdown(f"**{hit['rank']}. {hit['fault'].replace('_', ' ')}**: {hit['incident']}")
            st.markdown(f"- Likely cause: {hit['cause']}\n- Fix: {hit['fix']}\n- Prevention: {hit['prevention']}")