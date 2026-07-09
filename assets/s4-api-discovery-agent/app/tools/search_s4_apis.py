"""Tool: search_s4_apis — search for S/4HANA APIs by natural language query."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


@tool
async def search_s4_apis(query: str, top: int = 10) -> str:
    """Search for SAP S/4HANA APIs relevant to a natural language query.

    Args:
        query: Natural language description of the business need or API you are looking for.
        top: Maximum number of results to return (default 10, maximum 100).

    Returns:
        JSON string with matching APIs including name, description, ORD ID, and spec type.
    """
    if not query or not query.strip():
        return json.dumps({"error": "query cannot be empty", "results": []})
    top = min(int(top), 100)

    # This tool delegates to the ibd-mcp-server tool injected at runtime.
    # The agent LLM will call the MCP-backed sap_knowledge_graph_api_discovery tool.
    # This function is a thin wrapper that formats the intent clearly.
    return json.dumps({
        "query": query,
        "top": top,
        "message": f"Delegating search for '{query}' (top={top}) to SAP Knowledge Graph API discovery tool.",
        "instructions": "Use the sap_knowledge_graph_api_discovery MCP tool with this query to get results.",
    })


def create_search_tool(mcp_discovery_fn: Any) -> Any:
    """Factory that creates a search_s4_apis tool wrapping a real MCP discovery function.

    Args:
        mcp_discovery_fn: Callable that accepts (query: str) and returns API results.

    Returns:
        A LangChain StructuredTool wrapping the provided discovery function.
    """
    from langchain_core.tools import StructuredTool
    from pydantic import BaseModel, Field

    class SearchInput(BaseModel):
        query: str = Field(description="Natural language description of the business need or API you are looking for.")
        top: int = Field(default=10, description="Maximum number of results to return (max 100).")

    async def _run(query: str, top: int = 10) -> str:
        top = min(int(top), 100)
        try:
            result = await mcp_discovery_fn(query=query)
            if isinstance(result, str):
                data = json.loads(result)
            else:
                data = result
            results = data.get("results", [])[:top]
            return json.dumps({"query": query, "top": top, "results": results, "count": len(results)})
        except Exception as e:
            logger.error("search_s4_apis failed: %s", e)
            return json.dumps({"error": str(e), "results": []})

    return StructuredTool(
        name="search_s4_apis",
        description="Search for SAP S/4HANA APIs relevant to a natural language query. Returns a list of matching APIs with their ORD IDs, descriptions, and spec types.",
        args_schema=SearchInput,
        coroutine=_run,
        handle_tool_error=True,
    )
