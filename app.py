"""TripCraft's Streamlit UI; estimates and AI replies are produced by agent.py."""
import asyncio
import json
import os

import streamlit as st

from agent import Reply, chat, estimate
from catalog import ORIGIN, destinations, origins
from guardrails import check_input
from settings import flag, hosted_ai_enabled, number, retrieval_backend
from telemetry import RateLimiter
from tools_core import TripRequest


st.set_page_config(page_title="TripCraft | Travel planner", page_icon="🧭", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1180px; padding-top: 2.25rem; padding-bottom: 3rem;}
[data-testid="stMetric"] {border: 1px solid #d8e3dc; border-radius: 14px;
    padding: 16px; background: #fff; min-width: 0;}
[data-testid="stSidebar"] {border-right: 1px solid #d8e3dc;}
[data-testid="stTabs"] [role="tab"] {font-weight: 600; padding: 10px 16px;}
[data-testid="stChatMessage"] {border-radius: 14px;}
[data-testid="stForm"] {background: #fff; border-radius: 16px; padding: 18px;}
[data-testid="stExpander"] {background: #fff; border-radius: 12px;}
@media (max-width: 640px) {
 .block-container {padding-top: 1.5rem; padding-left: 1rem; padding-right: 1rem;}
 [data-testid="stTabs"] [role="tab"] {padding: 8px 10px;}
 [data-testid="stMetric"] {padding: 10px;}
}
</style>""", unsafe_allow_html=True)

for key, default in (("history", []), ("latest", None), ("last_plan", None), ("ai_count", 0)):
    if key not in st.session_state:
        st.session_state[key] = default


@st.cache_resource
def limiter():
    return RateLimiter(number("AI_REQUESTS_PER_HOUR", 30, 1, 1000), 3600)


@st.cache_resource
def demo_limiter():
    return RateLimiter(number("DEMO_REQUESTS_PER_MINUTE", 60, 1, 1000), 60)


def remember(reply):
    """Keep diagnostics for the latest request, but preserve the latest usable plan."""
    st.session_state.latest = reply
    if reply.status != "blocked" and (reply.estimates or reply.itineraries):
        st.session_state.last_plan = reply


def rupees(value):
    return f"₹{value:,.2f}"


def plan_text(reply):
    """Export only trip results, not chat history or internal request diagnostics."""
    lines = ["# TripCraft | Your trip plan", "", "Sample planning data; not live quotes or bookings.", ""]
    for d in reply.estimates:
        lines.extend([
            f'## {d["origin"]} to {d["destination"]}',
            f'{d["people"]} travellers, {d["nights"]} nights, {d["rooms_needed"]} rooms',
            f'- Transport per person: {rupees(d["travel_per_person"])}',
            f'- Lodging per person: {rupees(d["stay_share_per_person"])}',
            f'- Food & activities per person: {rupees(d["food_and_fun_per_person"])}',
            f'- Total per person: {rupees(d["total_per_person"])}',
            f'- Group estimate: {rupees(d["group_total_estimate"])}',
        ])
        if "within_budget" in d:
            label = "Remaining" if d["within_budget"] else "Over budget"
            if "group_budget" in d:
                lines.extend([f'- Group budget: {rupees(d["group_budget"])} total',
                              f'- {label} for the group: {rupees(abs(d["group_budget_remaining"]))}'])
            else:
                lines.extend([f'- Budget per person: {rupees(d["budget_per_person"])}',
                              f'- {label} per person: {rupees(abs(d["money_left_per_person"]))}'])
        lines.extend([d["assumptions"], d["data_status"], ""])
    for plan in reply.itineraries:
        lines.append(f'## {plan["origin"]} to {plan["destination"]}: {len(plan["days"])}-day itinerary ({plan["pace"]})')
        for day in plan["days"]:
            lines.extend([f'### Day {day["day"]}', f'- Morning: {day["morning"]}',
                          f'- Afternoon: {day["afternoon"]}', f'- Evening: {day["evening"]}', ""])
        lines.extend([plan["data_status"], ""])
    return "\n".join(lines)


def show_budget(d):
    with st.container(border=True):
        st.subheader("Estimated cost")
        st.caption(f'{d["origin"]} → {d["destination"]} · {d["people"]} travellers · {d["nights"]} nights · {d["rooms_needed"]} room(s)')
        a, b = st.columns(2)
        a.metric("Per person", rupees(d["total_per_person"]))
        b.metric("Group estimate", rupees(d["group_total_estimate"]))
        if "within_budget" in d:
            amount = rupees(abs(d["money_left_per_person"]))
            if d["within_budget"]:
                st.success(f"Within budget · {amount} remaining per person")
            else:
                st.warning(f"Over budget · {amount} extra per person")
            if "group_budget" in d:
                group_label = "remaining" if d["within_budget"] else "over budget"
                st.caption(f'Group budget: {rupees(d["group_budget"])} total · {rupees(abs(d["group_budget_remaining"]))} {group_label} for the group.')
            else:
                st.caption(f'Your budget: {rupees(d["budget_per_person"])} per person')
            if d["within_budget"] and d["money_left_per_person"] > 0:
                st.caption("Keep the remaining amount for optional upgrades or unexpected expenses. Raising your budget does not change the sample trip cost.")
            elif not d["within_budget"]:
                st.caption("Try fewer nights or another destination in the planner to reduce the estimate.")
        st.markdown("**Cost breakdown per person**")
        total = d["total_per_person"]
        for label, key in (("Transport", "travel_per_person"), ("Lodging", "stay_share_per_person"),
                           ("Food & activities", "food_and_fun_per_person")):
            value = d[key]
            st.progress(min(1.0, max(0.0, value / total)) if total > 0 else 0.0,
                        text=f"{label} — {rupees(value)}")
        st.caption(d["assumptions"])
        st.caption(d["data_status"])


def show_itinerary(plan):
    with st.container(border=True):
        st.subheader(f'{plan["destination"]} · {len(plan["days"])} days')
        st.caption(f'{plan["origin"]} → {plan["destination"]} · {plan["pace"].capitalize()} pace')
        for day in plan["days"]:
            with st.expander(f'Day {day["day"]} — {day["morning"]}', expanded=day["day"] <= 2):
                st.markdown(f'**Morning**  \n{day["morning"]}\n\n**Afternoon**  \n{day["afternoon"]}\n\n**Evening**  \n{day["evening"]}')
        st.caption(plan["data_status"])


available = hosted_ai_enabled()
places = destinations()
starting_cities = origins()
destination_names = [p["name"] for p in places]
with st.sidebar:
    st.markdown("## TripCraft")
    st.caption(f"{len(starting_cities)} starting cities · {len(places)} destinations")
    if available:
        st.success("AI assistant available")
        limit = number("AI_SESSION_LIMIT", 10, 1, 100)
        st.caption(f"AI messages remaining this session: {max(0, limit - st.session_state.ai_count)}")
    else:
        st.caption("Trip planner available. AI chat is currently off.")
    st.divider()
    if st.button("Clear trip & chat", use_container_width=True):
        st.session_state.history = []
        st.session_state.latest = None
        st.session_state.last_plan = None
        # Do not reset the request limit when the user clears the conversation.
        st.rerun()
    # Deployment-level diagnostics switch, not user authentication.
    # Leave it false/unset on shared deployments. Enable only on a private
    # local instance bound to localhost. No evidence UI is rendered otherwise.
    developer_mode = False
    if flag("ENABLE_DEVELOPER_MODE", False):
        developer_mode = st.toggle("Developer mode", value=False, help="Inspect retrieval, tool calls and request diagnostics.")
    if developer_mode:
        st.caption("Retrieval: " + retrieval_backend())
        if available:
            st.caption("Model: " + os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"))
    st.divider()
    st.caption("Trip prices are sample INR estimates. Verify current prices, schedules and availability before travel. No bookings are made.")
    st.caption("Your conversation is session-only. Save your plan before closing.")

st.title("TripCraft")
st.caption(f"Plan your next escape · {len(starting_cities)} starting cities · {len(places)} destinations")
plan_tab, chat_tab, *extra_tabs = st.tabs(["Trip planner", "AI assistant"] + (["Evidence"] if developer_mode else []))

with plan_tab:
    left, right = st.columns([1, 1.6], gap="large")
    with left:
        st.subheader("Your trip")
        with st.form("trip_form"):
            origin = st.selectbox("Starting city", starting_cities, index=starting_cities.index(ORIGIN), key="starting_city")
            place = st.selectbox("Destination", destination_names, index=destination_names.index("Goa"), key="destination")
            a, b = st.columns(2)
            people = a.number_input("Travellers", 1, 20, 4)
            nights = b.number_input("Nights", 1, 30, 3)
            budget = st.number_input("Budget per person (₹)", 0, 10_000_000, 12000, step=500)
            pace = st.selectbox("Itinerary pace", ["balanced", "relaxed"], format_func=str.capitalize)
            submit = st.form_submit_button("Calculate trip estimate", type="primary", use_container_width=True)
        if submit:
            if not demo_limiter().allow():
                st.warning("Planner is busy. Try again in a minute.")
            else:
                with st.spinner("Calculating your trip and itinerary…"):
                    remember(asyncio.run(estimate(TripRequest(place=place, origin=origin, people=int(people), nights=int(nights),
                        budget_per_person=float(budget)), pace=pace, backend=retrieval_backend())))
                if st.session_state.latest.status != "ok":
                    st.warning(st.session_state.latest.text)
        st.caption("Transport fares and stays are illustrative sample data, not live prices.")
    with right:
        st.subheader("Your travel plan")
        saved = st.session_state.last_plan
        if saved:
            st.caption("Latest calculated trip · Use the planner or AI assistant to update it.")
            if saved.status == "partial":
                st.warning("Only part of this request was completed. Retry the missing part before relying on the plan.")
            for d in saved.estimates:
                show_budget(d)
            for plan in saved.itineraries:
                show_itinerary(plan)
            st.download_button("Download trip plan", data=plan_text(saved), file_name="tripcraft-plan.md",
                               mime="text/markdown", use_container_width=True)
        else:
            with st.container(border=True):
                st.markdown("### Where would you like to go?")
                st.write("Choose your starting city, destination, number of travellers and budget to get a cost breakdown and a day-by-day itinerary.")
                st.caption("You can also ask the AI assistant for a trip using natural language when AI is available.")

with chat_tab:
    st.subheader("AI travel assistant")
    if available:
        st.caption(f"Ask about supported routes, costs or itineraries. Default starting city: {origin}. State a different city in your message to change it. Calculated plans appear in Trip planner.")
        if not st.session_state.history:
            st.info("Try: Plan a 3-night trip from Mumbai to Goa for 4 people, with ₹12,000 per person. Include a day-by-day itinerary.")
    else:
        st.info("AI chat is currently unavailable. You can still calculate costs and create itineraries in Trip planner.")
    for message in st.session_state.history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"].replace("See the Itinerary tab for the verified plan.",
                "See Trip planner for the verified itinerary.") if message["role"] == "assistant" else message["content"])
    query = st.chat_input("Ask for a plan or a budget estimate", disabled=not available)
    if query and available:
        blocked = check_input(query)
        safe = "[Blocked request]" if blocked else query
        if blocked:
            reply = Reply(blocked, status="blocked")
        elif st.session_state.ai_count >= limit or not limiter().allow():
            reply = Reply("AI request limit reached. You can still use the trip planner.", status="limited")
        else:
            st.session_state.ai_count += 1
            with st.spinner("Planning your trip…"):
                reply = asyncio.run(chat(query, st.session_state.history, default_origin=origin))
        remember(reply)
        st.session_state.history = (st.session_state.history + [{"role": "user", "content": safe},
            {"role": "assistant", "content": reply.text, "pending_trip": reply.pending_trip}])[-20:]
        st.rerun()

if developer_mode:
    with extra_tabs[0]:
        latest = st.session_state.latest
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
                st.dataframe(latest.trace, hide_index=True)
            else:
                st.caption("No tools executed.")
            with st.expander("Verified structured results"):
                st.json({"estimates": latest.estimates, "itineraries": latest.itineraries})
            st.download_button("Export request report", data=json.dumps(latest.public_dict(), indent=2, ensure_ascii=False),
                               file_name="tripcraft_report.json", mime="application/json")
        else:
            st.info("Run a trip plan to inspect the sources, tool calls and latency.")
