"""Dataset-driven offline regression; optional real Groq and MiniLM evaluation."""
import argparse
import asyncio
import json
import math
import os
from pathlib import Path
from statistics import median
from time import perf_counter
from agent import estimate,chat
from tools_core import TripRequest
from catalog import ORIGIN, canonical_origin
from rag import get_retrieval
from guardrails import check_input,check_output

ROOT=Path(__file__).resolve().parent

def load_cases():
    return json.loads((ROOT/"evals/cases.json").read_text(encoding="utf-8"))

def retrieval_score(ids,relevant):
    relevant=set(relevant)
    if not relevant:
        return {"hit":not ids,"recall":None,"reciprocal_rank":None}
    hits=[i for i,x in enumerate(ids,1) if x in relevant]
    return {"hit":bool(hits),"recall":len(set(ids)&relevant)/len(relevant),
            "reciprocal_rank":1/hits[0] if hits else 0.0}

def summarize(rows):
    summaries={}
    for group in sorted({r["category"] for r in rows}):
        selected=[r for r in rows if r["category"]==group]
        run=[r for r in selected if r["passed"] is not None]
        durations=sorted(r["latency_ms"] for r in run)
        summaries[group]={"passed":sum(r["passed"] is True for r in run),"total":len(run),
            "skipped":len(selected)-len(run),"median_latency_ms":round(median(durations),1) if durations else None,
            "p95_latency_ms":round(durations[math.ceil(.95*len(durations))-1],1) if durations else None}
        scores=[r["detail"] for r in run if "reciprocal_rank" in r["detail"] and r["detail"]["reciprocal_rank"] is not None]
        if scores:
            summaries[group].update(hit_at_3=round(sum(s["hit"] for s in scores)/len(scores),4),
                recall_at_3=round(sum(s["recall"] for s in scores)/len(scores),4),
                mrr_at_3=round(sum(s["reciprocal_rank"] for s in scores)/len(scores),4))
    return summaries

def score_live_case(case, reply):
    """Every requested output must be present, not only the monetary estimate."""
    successful={x["tool"] for x in reply.trace if x["status"]=="ok"}
    correct=case["tool"] in successful and reply.status=="ok"
    def route_matches(d):
        return (("origin" not in case or d.get("origin")==canonical_origin(case["origin"])) and
                ("place" not in case or d.get("destination")==case["place"]))
    if "expected" in case:
        correct=correct and any(d["total_per_person"]==case["expected"] and route_matches(d) and all(d.get(k)==case[k] for k in ("people","nights","budget_per_person") if k in case) for d in reply.estimates)
    if "days" in case:
        correct=correct and "plan_itinerary" in successful and any(len(d["days"])==case["days"] and route_matches(d) and ("nights" not in case or d.get("nights")==case["nights"]) for d in reply.itineraries)
    return correct

async def run(live=False,semantic=False):
    cases=load_cases()
    records=[]
    def add(category,case,passed,start,detail):
        records.append({"category":category,"id":case,"passed":passed,
                        "latency_ms":round((perf_counter()-start)*1000,1),"detail":detail})
    for c in cases["cost"]:
        start=perf_counter()
        request=TripRequest(origin=c.get("origin",ORIGIN), **{k:c[k] for k in ("place","people","nights","budget_per_person")})
        reply=await estimate(request)
        d=reply.estimates[0] if reply.estimates else {}
        passed=(d.get("total_per_person")==c["expected"] and d.get("group_total_estimate")==c["group"]
                and d.get("within_budget")==c["fits"] and d.get("origin")==canonical_origin(request.origin)
                and d.get("destination")==c["place"])
        add("offline_cost",c["id"],passed,start,{"expected":c["expected"],"actual":d.get("total_per_person"),
            "expected_group":c["group"],"actual_group":d.get("group_total_estimate"),"expected_fits":c["fits"],
            "actual_fits":d.get("within_budget"),"expected_origin":canonical_origin(request.origin),"actual_origin":d.get("origin"),"trace":reply.trace})
        days=reply.itineraries[0]["days"] if reply.itineraries else []
        add("offline_itinerary",c["id"],len(days)==c["nights"]+1 and [x["day"] for x in days]==list(range(1,c["nights"]+2))
            and reply.itineraries[0].get("origin")==canonical_origin(request.origin) and reply.itineraries[0].get("destination")==c["place"],
            start,{"expected_days":c["nights"]+1,"actual_days":len(days)})
    start=perf_counter()
    r=await estimate(TripRequest(place="Paris",people=2,nights=1))
    add("offline_cost","unknown-destination",r.status=="error" and not r.estimates,start,{"status":r.status})
    start=perf_counter()
    r=await estimate(TripRequest(origin="Paris",place="Goa",people=2,nights=1))
    add("offline_cost","unknown-origin",r.status=="error" and not r.estimates and not r.itineraries,start,{"status":r.status})
    for backend in ["tfidf","chroma-tfidf"]+(["minilm"] if semantic else []):
        for c in cases["retrieval"]:
            # An arbitrary nonsense query can still be near a dense embedding; exclude it
            # from semantic evaluation rather than claiming an uncalibrated abstention test.
            if backend=="minilm" and not c["relevant"]:
                continue
            start=perf_counter()
            r=get_retrieval(c["query"],backend=backend)
            ids=[x["id"] for x in r.tips]
            score=retrieval_score(ids,c["relevant"])
            used_backend={"tfidf":"TF-IDF (lexical)","chroma-tfidf":"Chroma + TF-IDF (lexical)","minilm":"Chroma + MiniLM (semantic)"}[backend]
            add("retrieval_"+backend,c["id"],score["hit"] and r.backend==used_backend,start,
                {"expected_ids":c["relevant"],"retrieved_ids":ids,"backend":r.backend,"warning":r.warning,**score})
    for c in cases["guard"]:
        start=perf_counter()
        blocked=check_input("x"*1501 if c["query"]=="__LONG__" else c["query"]) is not None
        add("guardrails",c["id"],blocked==c["blocked"],start,{"expected":c["blocked"],"actual":blocked})
    for text,estimate_exists,expected in [("INR 12345",False,True),("INR 11800",True,False),("gsk_"+"X"*30,True,True)]:
        start=perf_counter()
        blocked=check_output(text,estimate_exists) is not None
        add("guardrails","output-"+str(len(records)),blocked==expected,start,{"expected":expected,"actual":blocked})
    # Deterministic beta scenarios: real MCP for complete structured trips;
    # no provider access even if a production key happens to be configured.
    class NoModel:
        def bind_tools(self, tools):
            raise AssertionError("Clarification cases must not call an LLM")

    for c in cases.get("clarification", []):
        start=perf_counter()
        history=[]
        details=[]
        for step in c["steps"]:
            r=await chat(step["query"],history=history,model=NoModel(),semantic=False)
            d=r.estimates[0] if r.estimates else {}
            passed=(r.status==step["status"] and r.model_calls==0
                    and all(x in r.text for x in step.get("contains",[]))
                    and all(d.get(k)==v for k,v in step.get("expected",{}).items()))
            if step["status"] in ("error","clarify"):
                passed=passed and not r.trace and not r.estimates
            if "days" in step:
                passed=passed and bool(r.itineraries) and len(r.itineraries[0]["days"])==step["days"]
            details.append({"status":r.status,"passed":passed,"reason":r.reason,
                            "model_calls":r.model_calls,"estimate":d,"trace":r.trace})
            history.extend([{"role":"user","content":step["query"]},
                            {"role":"assistant","content":r.text,"pending_trip":r.pending_trip}])
        add("offline_clarification",c["id"],all(x["passed"] for x in details),start,{"steps":details})
    if live:
        key=bool(os.getenv("GROQ_API_KEY"))
        for c in cases["live"]:
            start=perf_counter()
            if not key:
                add("live_groq",c["id"],None,start,{"reason":"GROQ_API_KEY missing"})
                continue
            r=await chat(c["query"])
            add("live_groq",c["id"],score_live_case(c,r),start,
                {"status":r.status,"trace":r.trace,"verified_estimates":r.estimates,"itinerary_days":[len(d["days"]) for d in r.itineraries],
                 "model_calls":r.model_calls,"backend":r.retrieval})
    return records

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Uses real Groq API calls; requires a key.")
    parser.add_argument("--semantic",action="store_true",help="Require cached MiniLM, fails if fallback occurs.")
    parser.add_argument("--out",default="eval_results.json")
    a=parser.parse_args()
    rows=asyncio.run(run(a.live,a.semantic))
    report={"mode":"offline + requested live/semantic" if a.live or a.semantic else "offline, no LLM",
            "passed":sum(r["passed"] is True for r in rows),"total":sum(r["passed"] is not None for r in rows),
            "skipped":sum(r["passed"] is None for r in rows),"summary":summarize(rows),"results":rows}
    Path(a.out).write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    for cat,s in report["summary"].items():
        print(f'{cat}: {s["passed"]}/{s["total"]} passed, {s["skipped"]} skipped, median {s["median_latency_ms"]} ms')
    print(f'{report["passed"]}/{report["total"]} passed; {report["skipped"]} skipped')
    return 0 if report["passed"]==report["total"] and not report["skipped"] else 1
if __name__=="__main__":
    raise SystemExit(main())
