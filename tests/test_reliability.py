"""Regression tests for the independent edge audit. No live API key required."""
import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pydantic import ValidationError
from langchain_core.messages import AIMessage
from agent import chat, estimate, invoke_model, ModelFailure, retry_delay
from request_constraints import explicit_constraints
from tools_core import TripRequest, compute
from itinerary import ItineraryRequest, build_itinerary
from mcp_client import connect, call
from test_agent import FakeModel, tool

BASE = {"place": "Goa", "origin": "Mumbai", "people": 4, "nights": 3,
        "budget_per_person": 15000}
QUERY = "Calculate a trip from Mumbai to Goa for 4 people, 3 nights, budget INR 15000 each."


@pytest.mark.parametrize("changes", [
    {"place":"Nainital"}, {"people":2}, {"nights":1}, {"budget_per_person":12000},
    {"budget_per_person":None}, {"origin":"Bengaluru"},
])
def test_conflicting_tool_arguments_rejected(changes):
    m = FakeModel([tool("compute_trip_cost",BASE|changes), AIMessage(content="Here is your estimate.")])
    r = asyncio.run(chat(QUERY, model=m, semantic=False))
    assert not r.estimates and r.status == "error"
    assert r.trace[0]["status"] == "error"


def test_conflicting_tool_arguments_can_recover():
    m = FakeModel([tool("compute_trip_cost",BASE|{"place":"Nainital","people":2}),
                   tool("compute_trip_cost",BASE,"call2"), AIMessage(content="Corrected.")])
    r = asyncio.run(chat(QUERY, model=m, semantic=False))
    assert r.status == "ok" and r.estimates[0]["destination"] == "Goa"
    assert r.estimates[0]["people"] == 4 and r.estimates[0]["budget_per_person"] == 15000
    assert [x["status"] for x in r.trace] == ["error","ok"]


@pytest.mark.parametrize("query, message", [
    ("Calculate a Goa trip from Kashipur for 4 people, 3 nights.", "Unsupported starting city"),
    ("Calculate a trip from Mumbai to Paris for 4 people, 3 nights.", "Destination is not"),
    ("Compare the cost from Mumbai and Delhi NCR to Goa for 4 people, 3 nights.", "one origin"),
    ("Compare Goa and Manali for 4 people, 3 nights.", "one origin"),
    ("Calculate Goa for 0 people, 3 nights.", "people"),
    ("Calculate Goa for 4 people, 31 nights.", "nights"),
    ("Calculate Goa for 2.5 people, 3 nights.", "people"),
    ("Calculate Goa for 4 people, 3 nights, budget INR 30,000 each and INR 40,000 each.", "budget"),
])
def test_invalid_or_ambiguous_explicit_request_before_llm(query,message):
    r = asyncio.run(chat(query, model=FakeModel([]), semantic=False))
    assert r.status == "error" and message in r.text
    assert r.model_calls == 0 and not r.trace and not r.estimates


@pytest.mark.parametrize("query,expected", [
    ("3-night trip from Bombay to Goa for four people with ₹15,000 per person",
     {"place":"Goa","origin":"Mumbai","nights":3,"people":4,"budget_per_person":15000}),
    ("Goa trip from New Delhi for 2 travellers, 3 nights, budget 15k each",
     {"place":"Goa","origin":"Delhi NCR","nights":3,"people":2,"budget_per_person":15000}),
    ("Estimate from Noida to Puducherry for 2 nights and 2 people",
     {"place":"Pondicherry","origin":"Delhi NCR","nights":2,"people":2}),
])
def test_simple_intent_extraction(query,expected):
    fields, problem = explicit_constraints(query)
    assert problem is None and fields == expected


def test_daily_activity_request_completes_itinerary():
    m = FakeModel([tool("compute_trip_cost",BASE),AIMessage(content="Here is the plan.")])
    r = asyncio.run(chat(QUERY+" Tell me what to do each day.",model=m,semantic=False))
    assert r.status=="ok" and len(r.itineraries[0]["days"])==4
    assert r.trace[-1]["source"]=="completion_check"


def test_cost_request_with_only_itinerary_is_partial():
    m=FakeModel([tool("plan_itinerary",{"place":"Goa","origin":"Mumbai","nights":3}),
                 AIMessage(content="Here is the itinerary.")])
    r=asyncio.run(chat(QUERY,model=m,semantic=False))
    assert r.status=="partial" and r.itineraries and not r.estimates
    assert "No verified cost" in r.text


@pytest.mark.parametrize("query,prose", [
    ("How much is a trip from Mumbai to Goa for 4 people and 3 nights?","The trip costs 25000."),
    ("Calculate a trip from Mumbai to Goa for 4 people and 3 nights.","It will come to about twenty-five thousand."),
])
def test_no_unverified_price_in_explicit_cost_query(query,prose):
    r=asyncio.run(chat(query,model=FakeModel([AIMessage(content=prose)]),semantic=False))
    assert r.status in {"blocked","error"} and not r.estimates
    assert prose not in r.text


def test_plan_only_request_without_itinerary_is_error():
    r=asyncio.run(chat("Create an itinerary for Goa for 3 nights.",model=FakeModel([AIMessage(content="Enjoy your holiday!")]),semantic=False))
    assert r.status=="error" and "No verified itinerary" in r.text


def test_direct_plan_partial_when_itinerary_fails():
    import agent
    original=agent.call
    async def fail_plan(session,name,args):
        if name=="plan_itinerary":
            return {"error":"simulated failure"}
        return await original(session,name,args)
    with patch.object(agent,"call",new=fail_plan):
        r=asyncio.run(estimate(TripRequest(**BASE)))
    assert r.status=="partial" and r.estimates and not r.itineraries
    assert "itinerary tool failed" in r.text


@pytest.mark.parametrize("value",[True,False,"15000"])
def test_numeric_budget_strict(value):
    with pytest.raises(ValidationError):
        TripRequest(**(BASE|{"budget_per_person":value}))


def test_real_mcp_rejects_coercion():
    async def run():
        async with connect() as session:
            for changes in ({"budget_per_person":True},{"budget_per_person":"15000"},
                            {"people":True},{"people":"4"},{"nights":False}):
                assert "error" in await call(session,"compute_trip_cost",BASE|changes)
            assert "error" in await call(session,"plan_itinerary",{"place":"Goa","nights":True})
            assert (await call(session,"compute_trip_cost",BASE))["total_per_person"]==10800
    asyncio.run(run())


class RateLimitError(Exception):
    def __init__(self,after=None):
        if after is not None:
            self.response=SimpleNamespace(headers={"retry-after":str(after)})


class RateModel(FakeModel):
    async def ainvoke(self,messages):
        response=await super().ainvoke(messages)
        if isinstance(response,Exception):
            raise response
        return response


def test_persistent_rate_limit_counts_attempts(monkeypatch):
    async def no_wait(delay): assert 1 <= delay <= 3
    monkeypatch.setattr("agent.retry_sleep",no_wait)
    r=asyncio.run(chat(QUERY,model=RateModel([RateLimitError(),RateLimitError()]),semantic=False))
    assert r.status=="error" and r.model_calls==2 and "rate limit" in r.text.lower()


def test_long_retry_after_is_not_retried(monkeypatch):
    async def no_wait(delay): pytest.fail("Should not retry during a long rate limit")
    monkeypatch.setattr("agent.retry_sleep",no_wait)
    r=asyncio.run(chat(QUERY,model=RateModel([RateLimitError(60)]),semantic=False))
    assert r.status=="error" and r.model_calls==1 and "rate limit" in r.text.lower()


def test_short_retry_after_is_respected():
    assert 2 <= retry_delay(RateLimitError(2)) <= 3


def test_rate_limit_after_verified_cost_preserves_partial_evidence():
    m=RateModel([tool("compute_trip_cost",BASE),RateLimitError(60)])
    r=asyncio.run(chat(QUERY+" Include an itinerary.",model=m,semantic=False))
    assert r.status=="partial" and r.estimates and r.model_calls==2
    assert "rate limit" in r.text.lower() and "₹10,800.00" in r.text


def test_budget_cap_does_not_inflate_estimate():
    lower=compute(TripRequest(**(BASE|{"origin":"Bengaluru","budget_per_person":12000})))
    higher=compute(TripRequest(**(BASE|{"origin":"Bengaluru","budget_per_person":15000})))
    assert lower["total_per_person"]==higher["total_per_person"]==11800
    assert lower["money_left_per_person"]==200 and higher["money_left_per_person"]==3200


def test_long_itinerary_explicitly_discloses_limited_activities():
    plan=build_itinerary(ItineraryRequest(place="Goa",nights=30))
    assert len(plan["days"])==31
    assert "remaining days are flexible" in plan["data_status"]
