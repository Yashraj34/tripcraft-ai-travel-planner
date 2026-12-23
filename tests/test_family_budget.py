"""Regression cases from beta feedback; no live credentials or raw personal data."""
import asyncio

import pytest
from agent import chat
from request_constraints import explicit_constraints
from test_agent import FakeModel

BETA_QUERY = "2 adult and 2 children wan to travvel dehli to amritsar with budget 40000"


def history_for(query, reply):
    return [{"role": "user", "content": query},
            {"role": "assistant", "content": reply.text, "pending_trip": reply.pending_trip}]


@pytest.mark.parametrize("query,people", [
    ("2 adults and 2 children from Delhi to Amritsar, 3 nights", 4),
    ("two adults and three kids from Delhi to Amritsar, 3 nights", 5),
    ("4 travellers (2 adults and 2 children) from Delhi to Amritsar, 3 nights", 4),
    ("1 adult and 0 children from Delhi to Amritsar, 3 nights", 1),
])
def test_family_counts(query,people):
    fields, error = explicit_constraints(query)
    assert error is None and fields["people"] == people


@pytest.mark.parametrize("query", [
    "2 adults and 3 children, 4 travellers from Delhi to Amritsar",
    "15 adults and 6 children from Delhi to Amritsar",
    "2.5 adults and 2 children from Delhi to Amritsar",
    "2 adults and children from Delhi to Amritsar",
    "0 adults and 0 children from Delhi to Amritsar",
])
def test_invalid_family_counts(query):
    fields, error = explicit_constraints(query)
    assert error and "people" not in fields


def test_beta_query_clarifies_without_model_or_tool():
    r=asyncio.run(chat(BETA_QUERY,model=FakeModel([]),semantic=False))
    assert r.status=="clarify" and not r.model_calls and not r.trace and not r.estimates
    assert "4 travellers" in r.text and "nights" in r.text and "whole group or per person" in r.text
    assert r.pending_trip["fields"]["origin"] == "Delhi NCR"


def test_beta_followup_uses_verified_mcp_cost_and_exact_group_budget():
    async def run():
        initial=await chat(BETA_QUERY,model=FakeModel([]),semantic=False)
        r=await chat("3 nights, total budget",history=history_for(BETA_QUERY,initial),
                     model=FakeModel([]),semantic=False)
        assert r.status=="ok" and r.pending_trip is None and r.model_calls==0
        assert [x["tool"] for x in r.trace]==["compute_trip_cost"]
        d=r.estimates[0]
        assert (d["origin"],d["destination"],d["people"],d["nights"])==("Delhi NCR","Amritsar",4,3)
        assert d["budget_per_person"]==10000 and d["group_budget"]==40000
        assert d["total_per_person"]==7700 and d["group_total_estimate"]==30800
        assert d["group_budget_remaining"]==9200 and d["within_budget"]
        assert "no child-specific fares" in d["assumptions"]
    asyncio.run(run())


def test_incremental_clarification_preserves_route_and_count():
    async def run():
        a=await chat(BETA_QUERY,model=FakeModel([]),semantic=False)
        h=history_for(BETA_QUERY,a)
        b=await chat("3 nights",history=h,model=FakeModel([]),semantic=False)
        assert b.status=="clarify" and "whole group or per person" in b.text
        assert b.pending_trip["fields"]["nights"]==3
        c=await chat("total budget",history=h+history_for("3 nights",b),model=FakeModel([]),semantic=False)
        assert c.status=="ok" and c.estimates[0]["group_total_estimate"]==30800
    asyncio.run(run())


def test_explicit_group_and_per_person_consistent_including_itinerary():
    query=("Plan a 3-night trip from Delhi to Amritsar for 4 travellers "
           "(2 adults and 2 children). Total group budget is ₹40,000, equivalent to ₹10,000 per person. "
           "Include a day-by-day itinerary.")
    r=asyncio.run(chat(query,model=FakeModel([]),semantic=False))
    assert r.status=="ok" and r.model_calls==0 and len(r.itineraries[0]["days"])==4
    assert r.estimates[0]["group_budget"]==40000


def test_uneven_split_exact_group_budget():
    r=asyncio.run(chat("Calculate Delhi to Amritsar for 3 people, 1 night, group budget INR 11600.",
                       model=FakeModel([]),semantic=False))
    assert r.status=="ok"
    d=r.estimates[0]
    assert d["group_total_estimate"]==11600 and d["within_budget"] and d["group_budget_remaining"]==0


def test_inconsistent_budgets_need_clarification():
    r=asyncio.run(chat("Calculate Delhi to Amritsar for 4 people, 3 nights, total budget INR 40000, INR 12000 each.",
                       model=FakeModel([]),semantic=False))
    assert r.status=="clarify" and r.reason=="conflicting_budget" and not r.trace


def test_new_route_does_not_inherit_old_budget_or_people():
    a=asyncio.run(chat(BETA_QUERY,model=FakeModel([]),semantic=False))
    b=asyncio.run(chat("Calculate a new trip from Mumbai to Goa, 2 nights.",history=history_for(BETA_QUERY,a),
                       model=FakeModel([]),semantic=False))
    assert b.status=="clarify" and "How many travellers" in b.text
    fields=b.pending_trip["fields"]
    assert fields["place"]=="Goa" and "budget_unspecified" not in fields and "people" not in fields


def test_ambiguous_budget_does_not_guess():
    r=asyncio.run(chat("Calculate Goa for 4 people, 3 nights, budget 40000.",
                       model=FakeModel([]),semantic=False))
    assert r.status=="clarify" and not r.trace and r.model_calls==0


def test_partial_followup_can_replace_budget():
    async def run():
        a=await chat(BETA_QUERY,model=FakeModel([]),semantic=False)
        r=await chat("3 nights, INR 9000 per person",history=history_for(BETA_QUERY,a),
                     model=FakeModel([]),semantic=False)
        assert r.status=="ok" and r.estimates[0]["budget_per_person"]==9000
        assert "group_budget" not in r.estimates[0]
    asyncio.run(run())


def test_conflicting_budget_requires_replacement_before_calculation():
    q="Calculate Delhi to Amritsar for 4 people, 3 nights, total budget INR 40000, INR 12000 each."
    r=asyncio.run(chat(q,model=FakeModel([]),semantic=False))
    follow=asyncio.run(chat("okay",history=history_for(q,r),model=FakeModel([]),semantic=False))
    assert follow.status=="clarify" and not follow.trace and "corrected amount" in follow.text


def test_explicit_per_person_budget_prefix():
    fields,error=explicit_constraints("Delhi to Amritsar 4 people, 3 nights, per person budget INR 10000")
    assert error is None and fields["budget_per_person"]==10000
