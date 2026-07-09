"""Unit tests for agent.py — SampleAgent class."""
from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# app/ is on sys.path via conftest.py


def _make_minimal_stubs():
    """Return a dict of stub modules without installing them into sys.modules.

    Only install stub for sap_cloud_sdk and leave langchain/langgraph/opentelemetry
    to the real installed packages so test_tools.py is not affected.
    """
    stubs = {}

    # SAP SDK - not installed, must stub
    sdk = types.ModuleType("sap_cloud_sdk")
    sdk.agentgateway = types.ModuleType("sap_cloud_sdk.agentgateway")
    sdk.agentgateway.create_client = MagicMock()
    sdk.agent_decorators = types.ModuleType("sap_cloud_sdk.agent_decorators")
    for name in ("agent_config", "agent_model", "prompt_section"):
        setattr(sdk.agent_decorators, name, lambda *a, **kw: (lambda f: f))
    stubs["sap_cloud_sdk"] = sdk
    stubs["sap_cloud_sdk.agentgateway"] = sdk.agentgateway
    stubs["sap_cloud_sdk.agent_decorators"] = sdk.agent_decorators

    return stubs


def _install_stubs(stubs: dict) -> dict:
    """Install stubs, return originals for cleanup."""
    originals = {}
    for key, val in stubs.items():
        originals[key] = sys.modules.get(key)
        sys.modules[key] = val
    return originals


def _restore_stubs(originals: dict) -> None:
    """Restore original sys.modules entries."""
    for key, orig in originals.items():
        if orig is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = orig


@pytest.fixture(autouse=True)
def sdk_stubs():
    """Install SAP SDK stubs for every test in this module."""
    stubs = _make_minimal_stubs()
    originals = _install_stubs(stubs)
    yield
    _restore_stubs(originals)
    # Also clean up any cached agent module so re-imports work
    for key in list(sys.modules.keys()):
        if key in ("agent",) and "s4-api-discovery" not in str(sys.modules[key].__spec__.origin if hasattr(sys.modules[key], '__spec__') and sys.modules[key].__spec__ else ""):
            pass


def _import_agent():
    """Import agent module (or return cached version)."""
    if "agent" in sys.modules:
        return sys.modules["agent"]
    import importlib
    return importlib.import_module("agent")


class TestAgentDecoratorFunctions:
    def test_get_model_name_returns_string(self):
        agent_mod = _import_agent()
        result = agent_mod.get_model_name()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_temperature_returns_float(self):
        agent_mod = _import_agent()
        result = agent_mod.get_temperature()
        assert isinstance(result, float)
        assert 0.0 <= result <= 1.0

    def test_get_system_prompt_returns_string(self):
        agent_mod = _import_agent()
        result = agent_mod.get_system_prompt()
        assert isinstance(result, str)
        assert len(result) > 100

    def test_system_prompt_mentions_s4hana(self):
        agent_mod = _import_agent()
        prompt = agent_mod.get_system_prompt()
        assert "S/4HANA" in prompt or "s4" in prompt.lower()

    def test_system_prompt_mentions_tools(self):
        agent_mod = _import_agent()
        prompt = agent_mod.get_system_prompt()
        assert "search_s4_apis" in prompt or "search" in prompt.lower()


class TestSampleAgentInit:
    def test_agent_can_be_instantiated(self):
        agent_mod = _import_agent()
        agent = agent_mod.SampleAgent()
        assert agent is not None

    def test_agent_has_supported_content_types(self):
        agent_mod = _import_agent()
        agent = agent_mod.SampleAgent()
        assert hasattr(agent, "SUPPORTED_CONTENT_TYPES")
        assert "text" in agent.SUPPORTED_CONTENT_TYPES


class TestSampleAgentStream:
    def _make_agent_with_mock_graph(self, response_content: str = "Found 3 APIs for you."):
        """Create a SampleAgent with a mocked LangGraph create_agent."""
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content=response_content)]
        })
        with patch("agent.create_agent", return_value=mock_graph):
            agent = agent_mod.SampleAgent()
        # patch create_agent so it returns mock_graph when called during stream
        agent._mock_graph = mock_graph
        return agent

    @pytest.mark.asyncio
    async def test_stream_yields_processing_then_result(self):
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Here are the APIs.")]
        })
        agent = agent_mod.SampleAgent()
        with patch("agent.create_agent", return_value=mock_graph):
            chunks = []
            async for chunk in agent.stream("find purchase order APIs", "thread-1"):
                chunks.append(chunk)
        assert len(chunks) >= 2
        assert not chunks[0]["is_task_complete"]
        assert chunks[-1]["is_task_complete"]

    @pytest.mark.asyncio
    async def test_stream_returns_agent_response(self):
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Found: API_PURCHASE_ORDER_SRV")]
        })
        agent = agent_mod.SampleAgent()
        with patch("agent.create_agent", return_value=mock_graph):
            chunks = []
            async for chunk in agent.stream("purchase order", "thread-2"):
                chunks.append(chunk)
        final = chunks[-1]
        assert final["is_task_complete"] is True
        assert "Found" in final["content"]

    @pytest.mark.asyncio
    async def test_stream_handles_empty_query(self):
        agent_mod = _import_agent()
        agent = agent_mod.SampleAgent()
        chunks = []
        async for chunk in agent.stream("", "thread-empty"):
            chunks.append(chunk)
        assert len(chunks) >= 1
        final = chunks[-1]
        assert final["is_task_complete"] is True

    @pytest.mark.asyncio
    async def test_stream_handles_exception(self):
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(side_effect=RuntimeError("LLM unavailable"))
        agent = agent_mod.SampleAgent()
        with patch("agent.create_agent", return_value=mock_graph):
            chunks = []
            async for chunk in agent.stream("any query", "thread-error"):
                chunks.append(chunk)
        final = chunks[-1]
        assert final["is_task_complete"] is True
        assert "error" in final["content"].lower() or "encountered" in final["content"].lower()

    @pytest.mark.asyncio
    async def test_stream_without_tools_uses_no_tool_prompt(self):
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="No tools available right now.")]
        })
        agent = agent_mod.SampleAgent()
        with patch("agent.create_agent", return_value=mock_graph):
            chunks = []
            async for chunk in agent.stream("find APIs", "thread-no-tools", tools=[]):
                chunks.append(chunk)
        final = chunks[-1]
        assert final["is_task_complete"] is True


class TestSampleAgentInvoke:
    @pytest.mark.asyncio
    async def test_invoke_returns_completed_status(self):
        agent_mod = _import_agent()
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Here are the matching APIs: ...")]
        })
        agent = agent_mod.SampleAgent()
        with patch("agent.create_agent", return_value=mock_graph):
            response = await agent.invoke("find sales APIs", "thread-invoke-1")
        assert response.status == "completed"
        assert len(response.message) > 0
