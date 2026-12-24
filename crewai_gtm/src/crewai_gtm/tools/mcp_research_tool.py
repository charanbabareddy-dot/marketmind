"""
MCP RESEARCH TOOL
-----------------
This is the bridge between CrewAI and our MCP server.

    Research Agent -> MCPResearchTool -> MCP client -> MCP server (port 3001)
                   -> research_query() -> SerpAPI -> Google results

The MCP server runs as a separate process (mcp-server/server.py).
It must be running before the crew starts.
"""

import asyncio
import concurrent.futures
import json
import logging
import os
from typing import Type

from crewai.tools import BaseTool
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel, Field

log = logging.getLogger("crewai_gtm")

# Port 3001 = the port our MCP server uses.
# (The class notebook had 3000 here by mistake, which fails to connect.)
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:3001/mcp")

# Cost control: hard limit of web searches per run (PDF risk: "cost overruns").
MAX_RESEARCH_CALLS = 8


class ResearchQueryInput(BaseModel):
    """What the agent must send to the tool."""
    query: str = Field(..., description="The web search query to run.")


def run_async(coro):
    """Run an async function from normal (sync) code.

    If no event loop is running we use asyncio.run().
    If one IS running (for example inside a CrewAI Flow), asyncio.run() would
    crash, so we run it in a separate thread with its own loop.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class MCPResearchTool(BaseTool):
    name: str = "research_query"
    description: str = (
        "Search the web for market research evidence through the MCP server "
        "(SerpAPI). Returns JSON with title, snippet, link and accessed_at for each "
        "result. You have at most 8 searches for the whole task, so plan them."
    )
    args_schema: Type[BaseModel] = ResearchQueryInput

    # Counter lives on the tool object. A new tool is created for every run,
    # so every run starts again at 0.
    call_count: int = 0
    max_calls: int = MAX_RESEARCH_CALLS

    def _run(self, query: str) -> str:
        # 1. Stop if the search budget is used up (no API call is made)
        if self.call_count >= self.max_calls:
            return ("RESEARCH CALL LIMIT REACHED. No more searches are available. "
                    "Use the evidence you already have and mark gaps as "
                    "'Evidence insufficient'.")

        self.call_count += 1
        log.info("[MCP call %s/%s] %s", self.call_count, self.max_calls, query)

        # 2. Call the MCP server. Errors are returned as text so the agent can
        #    continue instead of the whole run crashing.
        try:
            return run_async(self._call_mcp(query))
        except Exception as exc:
            log.error("MCP call failed: %s", exc)
            return json.dumps({"error": "MCP research request failed",
                               "query": query, "details": str(exc)})

    async def _call_mcp(self, query: str) -> str:
        # Open a session with the MCP server, call the tool, read the text result
        async with streamablehttp_client(MCP_URL) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool("research_query",
                                                 arguments={"query": query})
                texts = [item.text for item in result.content if hasattr(item, "text")]
                if not texts:
                    return json.dumps({"error": "MCP tool returned no text", "query": query})
                return "\n".join(texts)
