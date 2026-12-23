"""Real LangChain/Groq SDK serialization against a mocked HTTP endpoint, no credentials."""
import asyncio
import json
import httpx
import pytest
from agent import chat
from test_agent import ARGS

def test_real_groq_sdk_tool_protocol():
    ChatGroq=pytest.importorskip("langchain_groq").ChatGroq
    calls=[]
    def handler(request):
        data=json.loads(request.content)
        calls.append(data)
        assert request.url.path.endswith("/chat/completions")
        assert any(t["function"]["name"]=="compute_trip_cost" for t in data["tools"])
        if len(calls)==1:
            message={"role":"assistant","content":None,"tool_calls":[{"id":"call_test","type":"function",
                     "function":{"name":"compute_trip_cost","arguments":json.dumps(ARGS)}}]}
            finish="tool_calls"
        else:
            tool_msg=next(m for m in data["messages"] if m["role"]=="tool")
            assert tool_msg["tool_call_id"]=="call_test"
            assert json.loads(tool_msg["content"])["total_per_person"]==11800
            message={"role":"assistant","content":"The sample estimate is INR 11800 per person."}
            finish="stop"
        return httpx.Response(200,json={"id":"fixture","object":"chat.completion","created":1,"model":"openai/gpt-oss-20b",
                   "choices":[{"index":0,"message":message,"finish_reason":finish}],
                   "usage":{"prompt_tokens":10,"completion_tokens":10,"total_tokens":20}})
    async def run():
        transport=httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport,trust_env=False) as ac:
            with httpx.Client(transport=transport,trust_env=False) as sc:
                model=ChatGroq(model="openai/gpt-oss-20b",api_key="dummy-not-a-real-key",
                               http_client=sc,http_async_client=ac,max_retries=0)
                return await chat("Goa for 4 people 3 nights",model=model,semantic=False)
    r=asyncio.run(run())
    assert len(calls)==2 and r.status=="ok" and r.estimates[0]["total_per_person"]==11800
