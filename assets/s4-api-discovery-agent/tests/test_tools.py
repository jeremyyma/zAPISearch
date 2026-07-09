"""Unit tests for the three agent tools."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

_APP_DIR = str(Path(__file__).parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)


# ---------------------------------------------------------------------------
# Tests for list_api_categories
# ---------------------------------------------------------------------------

from tools.list_api_categories import get_categories, list_api_categories


class TestListApiCategories:
    def test_get_categories_returns_list(self):
        cats = get_categories()
        assert isinstance(cats, list)
        assert len(cats) >= 5

    def test_each_category_has_required_fields(self):
        cats = get_categories()
        for cat in cats:
            assert "category" in cat
            assert "description" in cat
            assert "example_apis" in cat
            assert isinstance(cat["example_apis"], list)

    @pytest.mark.asyncio
    async def test_list_api_categories_returns_json(self):
        result = await list_api_categories.ainvoke({})
        data = json.loads(result)
        assert "categories" in data
        assert data["total_categories"] == len(data["categories"])

    @pytest.mark.asyncio
    async def test_finance_category_exists(self):
        result = await list_api_categories.ainvoke({})
        data = json.loads(result)
        names = [c["category"] for c in data["categories"]]
        assert "Finance" in names

    @pytest.mark.asyncio
    async def test_usage_hint_is_present(self):
        result = await list_api_categories.ainvoke({})
        data = json.loads(result)
        assert "usage_hint" in data


# ---------------------------------------------------------------------------
# Tests for search_s4_apis
# ---------------------------------------------------------------------------

from tools.search_s4_apis import create_search_tool, search_s4_apis


class TestSearchS4Apis:
    @pytest.mark.asyncio
    async def test_empty_query_returns_error(self):
        result = await search_s4_apis.ainvoke({"query": ""})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_whitespace_query_returns_error(self):
        result = await search_s4_apis.ainvoke({"query": "   "})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_valid_query_returns_response(self):
        result = await search_s4_apis.ainvoke({"query": "purchase order APIs"})
        data = json.loads(result)
        assert "query" in data

    @pytest.mark.asyncio
    async def test_top_is_capped_at_100(self):
        result = await search_s4_apis.ainvoke({"query": "test", "top": 500})
        data = json.loads(result)
        assert data.get("top", 500) <= 100

    @pytest.mark.asyncio
    async def test_create_search_tool_wraps_fn(self):
        mock_fn = AsyncMock(return_value=json.dumps({
            "results": [
                {"ordId": "sap.s4:apiResource:API_SALES_ORDER_SRV:v1", "title": "Sales Order", "description": "Sales order API"},
                {"ordId": "sap.s4:apiResource:API_BILLING_DOCUMENT_SRV:v1", "title": "Billing Doc", "description": "Billing API"},
            ]
        }))
        tool = create_search_tool(mock_fn)
        result = await tool.ainvoke({"query": "sales", "top": 10})
        data = json.loads(result)
        assert data["count"] == 2
        mock_fn.assert_called_once_with(query="sales")

    @pytest.mark.asyncio
    async def test_create_search_tool_handles_error(self):
        mock_fn = AsyncMock(side_effect=RuntimeError("network down"))
        tool = create_search_tool(mock_fn)
        result = await tool.ainvoke({"query": "purchase orders"})
        data = json.loads(result)
        assert "error" in data


# ---------------------------------------------------------------------------
# Tests for get_api_details
# ---------------------------------------------------------------------------

from tools.get_api_details import create_get_api_details_tool, get_api_details


class TestGetApiDetails:
    @pytest.mark.asyncio
    async def test_empty_ord_id_returns_error(self):
        result = await get_api_details.ainvoke({"ord_id": ""})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_whitespace_ord_id_returns_error(self):
        result = await get_api_details.ainvoke({"ord_id": "   "})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_valid_ord_id_returns_response(self):
        result = await get_api_details.ainvoke({"ord_id": "sap.s4:apiResource:API_BUSINESS_PARTNER:v2"})
        data = json.loads(result)
        assert "ord_id" in data

    @pytest.mark.asyncio
    async def test_create_details_tool_finds_matching_result(self):
        ord_id = "sap.s4:apiResource:API_BUSINESS_PARTNER:v2"
        mock_fn = AsyncMock(return_value=json.dumps({
            "results": [
                {"ordId": ord_id, "title": "Business Partner", "description": "Manages business partner data"},
                {"ordId": "sap.s4:apiResource:OTHER:v1", "title": "Other API"},
            ]
        }))
        tool = create_get_api_details_tool(mock_fn)
        result = await tool.ainvoke({"ord_id": ord_id})
        data = json.loads(result)
        assert data["details"]["ordId"] == ord_id

    @pytest.mark.asyncio
    async def test_create_details_tool_handles_not_found(self):
        mock_fn = AsyncMock(return_value=json.dumps({"results": []}))
        tool = create_get_api_details_tool(mock_fn)
        result = await tool.ainvoke({"ord_id": "sap.s4:apiResource:NONEXISTENT:v1"})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_create_details_tool_handles_mcp_error(self):
        mock_fn = AsyncMock(side_effect=ConnectionError("MCP server down"))
        tool = create_get_api_details_tool(mock_fn)
        result = await tool.ainvoke({"ord_id": "sap.s4:apiResource:API_SALES_ORDER_SRV:v1"})
        data = json.loads(result)
        assert "error" in data
