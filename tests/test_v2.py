"""V2 regression tests: actual retrieval, guardrails, rate limits and tool orchestration."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from pydantic import ValidationError
from langchain_core.messages import AIMessage
from itinerary import ItineraryRequest,build_itinerary
from rag import get_retrieval,semantic_index
from telemetry import RateLimiter
from agent import chat, estimate, invoke_model, ModelFailure
from guardrails import check_output
from tools_core import TripRequest,compute
from mcp_client import connect,call
from test_agent import FakeModel,tool,ARGS

@pytest.mark.parametrize("nights",[1,3,30])
def test_itinerary_length(nights):
    result=build_itinerary(ItineraryRequest(place="Goa",nights=nights))
    assert [d["day"] for d in result["days"]]==list(range(1,nights+2))
    assert result["days"][0]["morning"]=="Travel / arrival"
    assert result["days"][-1]["morning"]=="Check out"

def test_itinerary_unknown():
    assert "error" in build_itinerary(ItineraryRequest(place="Paris",nights=2))

@pytest.mark.parametrize("kwargs",[{"nights":0},{"nights":True},{"pace":"wild"},{"nights":31},{"extra":"x"}])
def test_itinerary_validation(kwargs):
    with pytest.raises(ValidationError):
        ItineraryRequest(**({"place":"Goa","nights":3}|kwargs))

def test_group_total_exact():
    d=compute(TripRequest(place="Manali",people=3,nights=4))
    assert d["group_total_estimate"]==62600
    assert d["total_per_person"]==20866.67

def test_tfidf_retrieval_and_abstain():
    r=get_retrieval("Manali July hill trips rain",backend="tfidf")
    assert r.tips[0]["id"]=="hills"
    assert get_retrieval("zyxq pqqzz",backend="tfidf").tips==[]

def test_chroma_real_vector_search():
    pytest.importorskip("chromadb")
    r=get_retrieval("Manali hill trips July rain",backend="chroma-tfidf")
    assert r.backend=="Chroma + TF-IDF (lexical)" and r.tips[0]["id"]=="hills"

def test_semantic_fallback(monkeypatch):
    def fail():
        raise RuntimeError("model not cached")
    monkeypatch.setattr("rag.semantic_index",fail)
    monkeypatch.setattr("rag._failed_until",0.0)
    r=get_retrieval("Goa beach",backend="minilm")
    assert r.backend=="TF-IDF (lexical)" and r.warning and r.tips[0]["id"]=="beach"

def test_dense_adapter_fake_embedder_real_chroma(monkeypatch):
    # Test dense vector integration without claiming pretrained semantic quality.
    pytest.importorskip("chromadb")
    import numpy as np
    from rag import tfidf_index, _collection
    vec,mat=tfidf_index()
    class Encoder:
        def encode(self,texts,**kwargs):
            return vec.transform(texts).toarray()
    collection=_collection("test_dense_adapter",mat.toarray().tolist())
    monkeypatch.setattr("rag.semantic_index",lambda:(Encoder(),collection))
    monkeypatch.setattr("rag._failed_until",0.0)
    r=get_retrieval("Manali hill rain",backend="minilm")
    assert r.backend=="Chroma + MiniLM (semantic)" and r.tips[0]["id"]=="hills"

def test_rate_limiter_clock():
    t=[0.0]
    limiter=RateLimiter(2,10,clock=lambda:t[0])
    assert limiter.allow() and limiter.allow() and not limiter.allow()
    t[0]=10
    assert limiter.allow()

@pytest.mark.parametrize("text",["Budget is ₹20000","INR 4500","3000 rupees"])
def test_unverified_price_guard(text):
    assert check_output(text,False)
    assert check_output(text,True) is None

def test_secret_guard_output():
    assert check_output("gsk_"+"X"*30,True)

def test_agent_unsupported_price():
    m=FakeModel([AIMessage(content="It costs INR 12345")])
    r=asyncio.run(chat("Goa costs for 4 people and 3 nights?",model=m,semantic=False))
    assert r.status=="blocked" and not r.estimates

def test_agent_invalid_then_recover():
    m=FakeModel([tool("compute_trip_cost",ARGS|{"people":0}),AIMessage(content="Please specify travellers.")])
    r=asyncio.run(chat("Estimate Goa for 4 people, 3 nights",model=m,semantic=False))
    assert r.trace[0]["status"]=="error" and not r.estimates
    assert r.status=="error"

def test_agent_itinerary_call():
    m=FakeModel([tool("plan_itinerary",{"place":"Goa","nights":3}),AIMessage(content="Here is your sample plan.")])
    r=asyncio.run(chat("Plan Goa 3 nights",model=m,semantic=False))
    assert r.status=="ok" and len(r.itineraries[0]["days"])==4
    assert r.trace[0]["tool"]=="plan_itinerary"

def test_direct_plan_via_mcp_and_telemetry():
    r=asyncio.run(estimate(TripRequest(**ARGS),pace="relaxed"))
    assert r.status=="ok" and len(r.trace)==2 and len(r.request_id)==12 and r.latency_ms>0
    assert r.estimates[0]["total_per_person"]==11800
    assert r.itineraries[0]["pace"]=="relaxed"

def test_retry_only_transient(monkeypatch):
    class APIConnectionError(Exception):
        pass
    class Model:
        count=0
        async def ainvoke(self, messages):
            self.count+=1
            if self.count==1:
                raise APIConnectionError()
            return AIMessage(content="Travel")
    model=Model()
    response,count=asyncio.run(invoke_model(model,[]))
    assert count==2 and response.content=="Travel"

def test_no_retry_on_bad_request():
    class Model:
        count=0
        async def ainvoke(self,messages):
            self.count+=1
            raise ValueError("bad")
    model=Model()
    with pytest.raises(ModelFailure) as exc:
        asyncio.run(invoke_model(model,[]))
    assert exc.value.attempts==1
    assert model.count==1

def test_model_failure_is_safe():
    class BadModel:
        def bind_tools(self,tools):return self
        async def ainvoke(self,messages):raise ValueError("sensitive diagnostic")
    r=asyncio.run(chat("Goa trip",model=BadModel(),semantic=False))
    assert r.status=="error" and "sensitive diagnostic" not in r.text
