import pytest
from eval import load_cases,retrieval_score,summarize

def test_dataset_unique_ids():
    cases=load_cases()
    ids=[c["id"] for group in cases.values() for c in group]
    assert len(ids)==len(set(ids))
    assert len(cases["cost"])>=8

def test_retrieval_metrics():
    s=retrieval_score(["wrong","right"],["right","missing"])
    assert s=={"hit":True,"recall":0.5,"reciprocal_rank":0.5}

def test_abstention_metrics():
    assert retrieval_score([],[])["hit"]
    assert not retrieval_score(["irrelevant"],[])["hit"]

def test_summary_separates_skipped():
    rows=[{"category":"live","passed":None,"latency_ms":0,"detail":{}},
          {"category":"live","passed":True,"latency_ms":12,"detail":{}}]
    s=summarize(rows)["live"]
    assert s["total"]==1 and s["passed"]==1 and s["skipped"]==1


def test_live_combined_case_requires_itinerary():
    from agent import Reply
    from eval import score_live_case
    case={"tool":"compute_trip_cost","expected":11800,"days":4}
    r=Reply("sample",trace=[{"tool":"compute_trip_cost","status":"ok"}],
           estimates=[{"total_per_person":11800}])
    assert not score_live_case(case,r)
    r.itineraries=[{"days":[1,2,3,4]}]
    assert not score_live_case(case,r)
    r.trace.append({"tool":"plan_itinerary","status":"ok"})
    assert score_live_case(case,r)
