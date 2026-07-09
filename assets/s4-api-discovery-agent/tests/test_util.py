"""Unit tests for util.py — MCP tool utility helpers."""
from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure app/ is on sys.path for peer-level imports
_APP_DIR = str(Path(__file__).parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)


# ---------------------------------------------------------------------------
# Helpers to stub heavy imports before we import util
# ---------------------------------------------------------------------------

def _stub_sap_sdk():
    sdk = types.ModuleType("sap_cloud_sdk")
    sdk.agentgateway = types.ModuleType("sap_cloud_sdk.agentgateway")
    sdk.agentgateway.create_client = MagicMock()
    sdk.agent_decorators = types.ModuleType("sap_cloud_sdk.agent_decorators")
    for name in ("agent_config", "agent_model", "prompt_section"):
        setattr(sdk.agent_decorators, name, lambda *a, **kw: (lambda f: f))
    sys.modules.setdefault("sap_cloud_sdk", sdk)
    sys.modules.setdefault("sap_cloud_sdk.agentgateway", sdk.agentgateway)
    sys.modules.setdefault("sap_cloud_sdk.agent_decorators", sdk.agent_decorators)


_stub_sap_sdk()

from util import (  # noqa: E402
    MCP_MAX_RESPONSE_CHARS,
    _is_retryable_error,
    call_mcp_tool_with_retry,
    enhance_tool_description,
    enhance_tool_name,
)


# ---------------------------------------------------------------------------
# Tests for enhance_tool_name
# ---------------------------------------------------------------------------

class TestEnhanceToolName:
    def _make_tool(self, server_name: str, name: str):
        t = MagicMock()
        t.server_name = server_name
        t.name = name
        t.fragment_name = None
        return t

    def test_basic_name(self):
        t = self._make_tool("sap.s4:apiResource:CE_COSTCENTER_0001:v1", "list_cost_centers")
        result = enhance_tool_name(t)
        assert "list_cost_centers" in result
        assert len(result) <= 64

    def test_long_name_is_truncated(self):
        t = self._make_tool("sap.s4:apiResource:VERY_LONG_RESOURCE_NAME_EXCEEDING_LIMITS:v1", "a" * 60)
        result = enhance_tool_name(t)
        assert len(result) <= 64

    def test_none_returns_empty(self):
        assert enhance_tool_name(None) == ""

    def test_special_chars_sanitized(self):
        t = self._make_tool("sap.s4:apiResource:MY-API:v1", "my/tool")
        result = enhance_tool_name(t)
        assert "/" not in result
        assert "-" in result or "_" in result


# ---------------------------------------------------------------------------
# Tests for enhance_tool_description
# ---------------------------------------------------------------------------

class TestEnhanceToolDescription:
    def _make_tool(self, server_name: str, description: str, fragment_name: str | None = None):
        t = MagicMock()
        t.server_name = server_name
        t.description = description
        t.fragment_name = fragment_name
        return t

    def test_includes_server_label(self):
        t = self._make_tool("my-server", "Does something", fragment_name="my-server")
        result = enhance_tool_description(t)
        assert "my-server" in result

    def test_includes_description(self):
        t = self._make_tool("svr", "A great API description")
        result = enhance_tool_description(t)
        assert "A great API description" in result

    def test_none_returns_empty(self):
        assert enhance_tool_description(None) == ""


# ---------------------------------------------------------------------------
# Tests for _is_retryable_error
# ---------------------------------------------------------------------------

class TestIsRetryableError:
    def test_generic_exception_is_retryable(self):
        assert _is_retryable_error(RuntimeError("oops")) is True

    def test_value_error_is_retryable(self):
        assert _is_retryable_error(ValueError("bad")) is True

    def test_http_5xx_is_retryable(self):
        import httpx
        response = MagicMock()
        response.status_code = 503
        exc = httpx.HTTPStatusError("error", request=MagicMock(), response=response)
        assert _is_retryable_error(exc) is True

    def test_http_4xx_is_not_retryable(self):
        import httpx
        response = MagicMock()
        response.status_code = 404
        exc = httpx.HTTPStatusError("not found", request=MagicMock(), response=response)
        assert _is_retryable_error(exc) is False

    def test_http_400_is_not_retryable(self):
        import httpx
        response = MagicMock()
        response.status_code = 400
        exc = httpx.HTTPStatusError("bad request", request=MagicMock(), response=response)
        assert _is_retryable_error(exc) is False


# ---------------------------------------------------------------------------
# Tests for call_mcp_tool_with_retry
# ---------------------------------------------------------------------------

class TestCallMcpToolWithRetry:
    def _make_client_and_tool(self, return_value="result"):
        client = MagicMock()
        client.call_mcp_tool = AsyncMock(return_value=return_value)
        tool = MagicMock()
        return client, tool

    @pytest.mark.asyncio
    async def test_success_on_first_attempt(self):
        client, tool = self._make_client_and_tool("api data")
        result = await call_mcp_tool_with_retry(client, tool, user_token="tok123")
        assert result == "api data"
        client.call_mcp_tool.assert_called_once()

    @pytest.mark.asyncio
    async def test_none_tool_raises(self):
        client = MagicMock()
        with pytest.raises(ValueError, match="Tool cannot be None"):
            await call_mcp_tool_with_retry(client, None)

    @pytest.mark.asyncio
    async def test_truncates_large_response(self):
        big_response = "x" * (MCP_MAX_RESPONSE_CHARS + 500)
        client, tool = self._make_client_and_tool(big_response)
        with patch("util._MCP_RETRY_DELAY", 0):
            result = await call_mcp_tool_with_retry(client, tool)
        assert len(result) <= MCP_MAX_RESPONSE_CHARS + 20  # some room for truncated marker
        assert "truncated" in result

    @pytest.mark.asyncio
    async def test_retries_on_failure_then_succeeds(self):
        client = MagicMock()
        call_count = 0

        async def _side_effect(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise RuntimeError("transient")
            return "success after retries"

        client.call_mcp_tool = _side_effect
        tool = MagicMock()
        with patch("util._MCP_RETRY_DELAY", 0):
            result = await call_mcp_tool_with_retry(client, tool)
        assert result == "success after retries"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_all_retries(self):
        from langchain_core.tools import ToolException
        client = MagicMock()
        client.call_mcp_tool = AsyncMock(side_effect=RuntimeError("always fails"))
        tool = MagicMock()
        with patch("util._MCP_RETRY_DELAY", 0):
            with pytest.raises(ToolException):
                await call_mcp_tool_with_retry(client, tool)
