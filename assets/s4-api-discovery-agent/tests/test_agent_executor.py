"""Unit tests for agent_executor.py."""
from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# app/ is on sys.path via conftest.py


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


def _make_context(query: str = "find APIs", context_id: str = "ctx-1"):
    ctx = MagicMock()
    ctx.get_user_input.return_value = query
    ctx.current_task = MagicMock()
    ctx.current_task.id = "task-1"
    ctx.current_task.context_id = context_id
    ctx.message = MagicMock()
    return ctx


def _make_event_queue():
    eq = MagicMock()
    eq.enqueue_event = AsyncMock()
    return eq


class TestAgentExecutorInit:
    def test_executor_can_be_created(self):
        with patch("agent.create_agent", return_value=MagicMock()):
            from agent_executor import AgentExecutor
            executor = AgentExecutor()
            assert executor.agent is not None

    def test_executor_has_skill_tools(self):
        with patch("agent.create_agent", return_value=MagicMock()):
            from agent_executor import AgentExecutor
            executor = AgentExecutor()
            assert isinstance(executor.skill_tools, list)


class TestAgentExecutorExecute:
    @pytest.mark.asyncio
    async def test_execute_streams_complete(self):
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Here are your APIs")]
        })
        with patch("agent.create_agent", return_value=mock_graph):
            from agent_executor import AgentExecutor
            import importlib
            import agent_executor as ae_mod
            executor = ae_mod.AgentExecutor()

        ctx = _make_context("find purchase order APIs")
        eq = _make_event_queue()

        updater = MagicMock()
        updater.add_artifact = AsyncMock()
        updater.complete = AsyncMock()
        updater.update_status = AsyncMock()

        with patch("agent_executor.TaskUpdater", return_value=updater), \
             patch("agent.create_agent", return_value=mock_graph), \
             patch("agent_executor.get_mcp_tools", new=AsyncMock(return_value=[])):
            await executor.execute(ctx, eq)

        updater.complete.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_handles_tool_load_error(self):
        mock_graph = MagicMock()
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Response")]
        })
        with patch("agent.create_agent", return_value=mock_graph):
            import agent_executor as ae_mod
            executor = ae_mod.AgentExecutor()

        ctx = _make_context("find APIs")
        eq = _make_event_queue()
        updater = MagicMock()
        updater.add_artifact = AsyncMock()
        updater.complete = AsyncMock()
        updater.update_status = AsyncMock()

        with patch("agent_executor.TaskUpdater", return_value=updater), \
             patch("agent.create_agent", return_value=mock_graph), \
             patch("agent_executor.get_mcp_tools", new=AsyncMock(side_effect=ValueError("no token"))):
            await executor.execute(ctx, eq)
        # Should still complete (graceful degradation)
        updater.complete.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_raises_server_error(self):
        with patch("agent.create_agent", return_value=MagicMock()):
            import agent_executor as ae_mod
            from a2a.utils.errors import ServerError
            executor = ae_mod.AgentExecutor()
        with pytest.raises(ServerError):
            await executor.cancel(_make_context(), _make_event_queue())


class TestAgentExecutorInputRequired:
    @pytest.mark.asyncio
    async def test_execute_handles_input_required(self):
        """Test that when agent yields require_user_input=True, the executor handles it."""
        mock_graph = MagicMock()
        # Simulate agent returning require_user_input
        mock_graph.ainvoke = AsyncMock(return_value={
            "messages": [MagicMock(content="Please clarify your query.")]
        })

        with patch("agent.create_agent", return_value=mock_graph):
            import agent_executor as ae_mod
            executor = ae_mod.AgentExecutor()

        # Patch the agent.stream to yield require_user_input=True
        async def _fake_stream(query, ctx_id, tools=None):
            yield {"is_task_complete": False, "require_user_input": False, "content": "Processing..."}
            yield {"is_task_complete": False, "require_user_input": True, "content": "Please clarify your query."}

        executor.agent.stream = _fake_stream

        ctx = _make_context("vague query")
        eq = _make_event_queue()
        updater = MagicMock()
        updater.add_artifact = AsyncMock()
        updater.complete = AsyncMock()
        updater.update_status = AsyncMock()

        with patch("agent_executor.TaskUpdater", return_value=updater), \
             patch("agent_executor.get_mcp_tools", new=AsyncMock(return_value=[])):
            await executor.execute(ctx, eq)

        # Should call update_status with input_required, NOT complete
        updater.update_status.assert_called()
        updater.complete.assert_not_called()
