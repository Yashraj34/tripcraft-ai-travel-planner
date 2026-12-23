"""TripCraft V2 Streamlit dashboard."""
import asyncio
import json
import os
import streamlit as st
import pandas as pd
from guardrails import check_input
from agent import chat,estimate
from catalog import destinations
from tools_core import TripRequest
from settings import hosted_ai_enabled, number, retrieval_backend
from telemetry import RateLimiter

st.set_page_config(page_title="TripCraft | AI Trip Planner",page_icon="🧭",layout="wide")
st.markdown("""
<style>
.block-container{max-width:1200px;padding-top:2rem}
[data-testid="stMetric"]{border:1px solid #d7e3e5;border-radius:12px;padding:15px;background:#fff}
[data-testid="stSidebar"]{border-right:1px solid #d7e3e5}
div[data-testid="stChatMessage"]{border-radius:12px}
</style>""",unsafe_allow_html=True)

for key,default in (("history",[]),("latest",None),("ai_count",0)):
    if key not in st.session_state:
        st.session_state[key]=default

@st.cache_resource
def limiter():
    return RateLimiter(number("AI_REQUESTS_PER_HOUR",30,1,1000),3600)

@st.cache_resource
def demo_limiter():
    return RateLimiter(number("DEMO_REQUESTS_PER_MINUTE",60,1,1000),60)

available=hosted_ai_enabled()
with st.sidebar:
    st.markdown("## TripCraft")
    st.caption("Plan, estimate, explore.")
    mode=st.radio("Mode",["Demo · no API key","AI · Groq"] if available else ["Demo · no API key"])
    live=mode.startswith("AI")
    if live:
        st.caption("Configured model: "+os.getenv("GROQ_MODEL","openai/gpt-oss-20b"))
        st.caption("Retrieval: "+retrieval_backend())
        st.caption(f"Session AI requests: {st.session_state.ai_count}/{number('AI_SESSION_LIMIT',10,1,100)}")
    else:
        st.caption("No-key planner. Uses real MCP tools, deterministic planning and local retrieval.")
        if not available:
            st.caption("AI chat is disabled by the host. See README to enable it locally.")
    st.divider()
    if st.button("Clear conversation",use_container_width=True):
        st.session_state.history=[]
        st.session_state.latest=None
        st.rerun()
    st.caption("10 sample Indian destinations · Bengaluru origin · INR · not live quotes or booking.")
    st.caption("Session-only conversation; export a copy before closing.")

st.title("A trip worth planning")
st.caption("Create an illustrative itinerary, check the budget, and inspect how every estimate was produced.")
left,right=st.columns([1,1.3],gap="large")
with left:
    st.subheader("Your trip")
    with st.form("trip_form"):
        place=st.selectbox("Destination",[p["name"] for p in destinations()],index=2)
        a,b=st.columns(2)
        people=a.number_input("Travellers",1,20,4)
        nights=b.number_input("Nights",1,30,3)
        budget=st.number_input("Budget per person (₹)",0,10_000_000,12000,step=500)
        pace=st.selectbox("Itinerary pace",["balanced","relaxed"])
        submit=st.form_submit_button("Calculate trip estimate",type="primary",use_container_width=True)
    if submit:
        if not demo_limiter().allow():
            st.warning("Planner is busy. Try again in a minute.")
        else:
            with st.spinner("Calling the MCP planning tools…"):
                st.session_state.latest=asyncio.run(estimate(TripRequest(place=place,people=int(people),nights=int(nights),
                      budget_per_person=float(budget)),pace=pace,backend=retrieval_backend()))
    latest=st.session_state.latest
    st.subheader("Budget breakdown")
    if latest and latest.estimates:
        d=latest.estimates[-1]
        st.markdown(f'**{d["destination"]}** · {d["people"]} travellers · {d["nights"]} nights')
        a,b=st.columns(2)
        a.metric("Per person",f'₹{d["total_per_person"]:,.2f}')
        b.metric("Group estimate",f'₹{d["group_total_estimate"]:,.2f}')
        st.bar_chart(pd.DataFrame({"Category":["Transport","Lodging","Food & activities"],
                      "INR":[d["travel_per_person"],d["stay_share_per_person"],d["food_and_fun_per_person"]]}),x="Category",y="INR")
        if "within_budget" in d:
            (st.success if d["within_budget"] else st.warning)(
                ("Within budget · ₹" if d["within_budget"] else "Over budget · ₹")+f'{abs(d["money_left_per_person"]):,.2f} per person')
        st.caption(f'{d["rooms_needed"]} room(s) · {d["assumptions"]}')
        st.caption(d["data_status"])
    elif latest and latest.status!="ok":
        st.warning(latest.text)
    else:
        st.info("Calculate a trip to view the budget.")

with right:
    route_tab,chat_tab,trace_tab=st.tabs(["Itinerary","AI assistant","Evidence"])
    with route_tab:
        if latest and latest.itineraries:
            plan=latest.itineraries[-1]
            st.subheader(f'{plan["destination"]} · {len(plan["days"])} days')
            for day in plan["days"]:
                with st.expander(f'Day {day["day"]} — {day["morning"]}',expanded=day["day"]<=2):
                    st.markdown(f'**Morning:** {day["morning"]}\n\n**Afternoon:** {day["afternoon"]}\n\n**Evening:** {day["evening"]}')
            st.caption(plan["data_status"])
        else:
            st.info("Your day-by-day plan will appear here.")
    with chat_tab:
        if not live:
            st.info("Switch to AI mode to ask natural-language questions. The structured planner works without AI.")
        for m in st.session_state.history:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
        query=st.chat_input("Ask for a plan or a budget estimate",disabled=not live)
        if query:
            safe="[Blocked request]" if check_input(query) else query
            if check_input(query):
                from agent import Reply
                r=Reply(check_input(query),status="blocked")
            elif st.session_state.ai_count>=number("AI_SESSION_LIMIT",10,1,100) or not limiter().allow():
                from agent import Reply
                r=Reply("AI request limit reached. Use the no-key planner.",status="limited")
            else:
                st.session_state.ai_count+=1
                with st.spinner("Retrieving context and calling tools…"):
                    r=asyncio.run(chat(query,st.session_state.history))
            st.session_state.latest=r
            st.session_state.history=(st.session_state.history+[{"role":"user","content":safe},
                {"role":"assistant","content":r.text}])[-20:]
            st.rerun()
    with trace_tab:
        if latest:
            st.caption(f'Request: {latest.request_id or "local UI"} · {latest.latency_ms:.0f} ms · Status: {latest.status}')
            if latest.retrieval_warning:
                st.warning(latest.retrieval_warning)
            st.markdown("**Retrieved source snippets**")
            st.caption(latest.retrieval)
            for tip in latest.tips:
                st.markdown(f'**[{tip["id"]}]** {tip["text"]}')
            if not latest.tips:
                st.caption("No relevant source retrieved.")
            st.markdown("**Tool execution trace**")
            if latest.trace:
                st.dataframe(pd.DataFrame(latest.trace),hide_index=True)
            else:
                st.caption("No tools executed.")
            with st.expander("Verified structured results"):
                st.json({"estimates":latest.estimates,"itineraries":latest.itineraries})
            st.download_button("Export request report",data=json.dumps(latest.public_dict(),indent=2,ensure_ascii=False),
                               file_name="tripcraft_report.json",mime="application/json")
        else:
            st.info("Run a trip plan to inspect the sources, tool calls and latency.")
