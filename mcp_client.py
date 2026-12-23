"""Start MCP server per request and decode tool results."""
import json
import sys
from datetime import timedelta
from settings import MCP_TIMEOUT
from contextlib import asynccontextmanager
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

@asynccontextmanager
async def connect():
    server = StdioServerParameters(command=sys.executable,
        args=[str(Path(__file__).with_name("trip_mcp_server.py"))])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=MCP_TIMEOUT)) as session:
            await session.initialize()
            yield session

def decode(result):
    if result.isError:
        return {"error":"Tool rejected the input or failed."}
    value = result.structuredContent
    if value is not None:
        return value["result"] if isinstance(value,dict) and set(value)=={"result"} else value
    try:
        return json.loads("".join(c.text for c in result.content if c.type=="text"))
    except (TypeError, ValueError):
        return {"error":"Unexpected tool response."}

async def call(session, name, args):
    return decode(await session.call_tool(name, args))
