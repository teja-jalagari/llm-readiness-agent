"""Web screen for the agent. Run with:  streamlit run app.py

Single-column layout so it works on a phone as well as a laptop.
"""
from html import escape

import streamlit as st

from lra import agent, llm, store
from lra.report import COPYRIGHT, change_request
from lra.scoring import AREAS

st.set_page_config(page_title="LLM Readiness Agent", page_icon="🔎", layout="centered")
st.markdown(
    """<style>
    .block-container{padding-top:1.5rem;max-width:860px}
    @media (max-width:640px){.block-container{padding-left:.8rem;padding-right:.8rem}h1{font-size:1.8rem!important}}
    .cmp{border-radius:10px;padding:10px 12px;margin:4px 0;white-space:pre-wrap;overflow-wrap:anywhere}
    .was{background:rgba(255,92,138,.14)}.now{background:rgba(143,211,255,.22)}
    footer{visibility:hidden}.copy{margin-top:2rem;font-size:.85rem;opacity:.7;text-align:center}
    </style>""",
    unsafe_allow_html=True,
)

st.title("LLM Readiness Agent")
st.write("Checks whether a page can be found, read, trusted and quoted by AI answer engines, "
         "asks the AI tools who they cite, and drafts the changes. A person reviews before anything goes live.")

have = llm.available()
if not have:
    st.warning("No API key found. Add GEMINI_API_KEY to your .env file (free in Google AI Studio), then restart.")

with st.form("check"):
    url = st.text_input("Page URL", placeholder="https://www.example.com/product")
    brand = st.text_input("Brand", placeholder="e.g. Dove")
    qs = st.text_area("Customer questions, one per line", placeholder="best shampoo for dry hair")
    providers = st.multiselect("AI tools to ask", options=have, default=have)
    with st.expander("Optional: paste the HTML instead of fetching (for pages that block bots)"):
        html = st.text_area("Page HTML", height=150)
    go = st.form_submit_button("Run the agent", type="primary", use_container_width=True, disabled=not have)

if go:
    if not url or not brand or not qs.strip():
        st.error("Add the page URL, the brand and at least one question.")
    else:
        status = st.status("Running…", expanded=True)
        try:
            r = agent.run(url, brand, qs.splitlines(), html=html or None, providers=providers or None,
                          log=lambda m: status.write(m))
            status.update(label="Done", state="complete", expanded=False)
            st.session_state["result"] = r
        except Exception as e:
            status.update(label="Something went wrong", state="error")
            st.error(str(e))

r = st.session_state.get("result")
if r:
    st.metric("LLM readiness", f"{r['total']}/100")
    st.metric("Brand cited in AI answers", f"{int(r['brand_cited_share'] * 100)}%")
    st.write(r.get("summary") or "")

    t1, t2, t3, t4 = st.tabs(["Scores", "Who AI cites", "Changes", "History"])
    with t1:
        for k, name, w in AREAS:
            v, why = (r["scores"].get(k) or [0, ""])[:2]
            st.write(f"**{name}** · {v}/100")
            st.progress(max(0, min(100, int(v or 0))) / 100)
            st.caption(why)
    with t2:
        for a in r["answers"]:
            st.markdown(f"**{a['provider']}** – {a['question']}")
            if a["error"]:
                st.caption(f"Error: {a['error'][:200]}")
                continue
            st.caption("Brand cited" if a["brand_cited"] else "Brand not cited")
            for c in a["citations"][:5]:
                st.markdown(f"- [{c.get('title') or c['url']}]({c['url']})")
        for x in r.get("page_fit") or []:
            st.info(f"**{x.get('q')}** – fit: {x.get('fit')}. {x.get('note')} **Do this:** {x.get('recommendation')}")
    with t3:
        for i, c in enumerate(r.get("changes") or [], 1):
            st.markdown(f"**{i}. {c.get('type', '')}: {c.get('where', '')}**")
            st.markdown(f"<div class='cmp was'><b>Current</b><br>{escape(str(c.get('current', '')))}</div>"
                        f"<div class='cmp now'><b>Change to</b><br>{escape(str(c.get('new', '')))}</div>",
                        unsafe_allow_html=True)
            st.caption(f"Why: {c.get('why', '')}")
        st.download_button("Download change request (.md)", change_request(r),
                           file_name=f"change-request-{r['brand'].lower()}.md", use_container_width=True)
    with t4:
        rows = store.history(r["url"])
        if len(rows) > 1:
            st.line_chart({"Score": [x["total"] for x in rows]})
        for x in rows:
            st.write(f"{x['run_at'][:16].replace('T', ' ')} · {x['total']}/100 · brand cited {int(x['brand_cited_share'] * 100)}%")

st.markdown(f"<div class='copy'>LLM Readiness Agent · {COPYRIGHT}</div>", unsafe_allow_html=True)
