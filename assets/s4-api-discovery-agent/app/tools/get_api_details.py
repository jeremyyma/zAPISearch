"""Tool: get_api_details — fetch detailed information about a specific S/4HANA API by ORD ID."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


@tool
async def get_api_details(ord_id: str) -> str:
    """Get detailed information about a specific SAP S/4HANA API by its ORD ID.

    Args:
        ord_id: The ORD ID of the API resource (e.g. 'sap.s4:apiResource:API_BUSINESS_PARTNER:v2').

    Returns:
        JSON string with full API details including description, spec type, endpoints, and documentation URL.
    """
    if not ord_id or not ord_id.strip():
        return json.dumps({"error": "ord_id cannot be empty"})

    # Thin wrapper; actual resolution is done by the MCP tool at runtime.
    return json.dumps({
        "ord_id": ord_id,
        "message": f"Fetching details for ORD ID '{ord_id}' via SAP Knowledge Graph.",
        "instructions": "Use the sap_knowledge_graph_api_discovery MCP tool with ord_id as the query to get full details.",
    })


def create_get_api_details_tool(mcp_discovery_fn: Any) -> Any:
    """Factory that creates a get_api_details tool wrapping a real MCP discovery function.

    Args:
        mcp_discovery_fn: Callable that accepts (query: str) and returns API results.

    Returns:
        A LangChain StructuredTool.
    """
    from langchain_core.tools import StructuredTool
    from pydantic import BaseModel, Field

    class DetailsInput(BaseModel):
        ord_id: str = Field(description="The ORD ID of the API resource.")

    async def _run(ord_id: str) -> str:
        if not ord_id or not ord_id.strip():
            return json.dumps({"error": "ord_id cannot be empty"})
        try:
            result = await mcp_discovery_fn(query=ord_id)
            if isinstance(result, str):
                data = json.loads(result)
            else:
                data = result
            results = data.get("results", [])
            # Try to find exact ORD ID match
            match = next((r for r in results if r.get("ordId") == ord_id), results[0] if results else None)
            if not match:
                return json.dumps({"error": f"No API found with ORD ID '{ord_id}'", "ord_id": ord_id})
            return json.dumps({"ord_id": ord_id, "details": match})
        except Exception as e:
            logger.error("get_api_details failed for %s: %s", ord_id, e)
            return json.dumps({"error": str(e), "ord_id": ord_id})

    return StructuredTool(
        name="get_api_details",
        description="Get detailed information about a specific SAP S/4HANA API by its ORD ID. Returns full spec, description, endpoints, and documentation URL.",
        args_schema=DetailsInput,
        coroutine=_run,
        handle_tool_error=True,
    )
