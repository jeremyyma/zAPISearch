"""Unit tests for mcp_tools.py — MCP tool loader with mock mode."""
from __future__ import annotations

import importlib
import json
import os
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

# IBD_TESTING is set by conftest.py before this module is imported
_APP_DIR = str(Path(__file__).parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)


def _stub_sap_sdk():
    """Stub SAP SDK modules so mcp_tools can be imported without the real SDK."""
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


def _get_mcp_tools_module():
    """Import mcp_tools lazily so stubs are in place first."""
    if "mcp_tools" in sys.modules:
        return sys.modules["mcp_tools"]
    return importlib.import_module("mcp_tools")


class TestBuildMockTools:
    def test_loads_tools_from_mcp_mock_json(self, tmp_path):
        mcp = _get_mcp_tools_module()
        mock_json = {
            "servers": {
                "test-server": {
                    "tools": {
                        "my_tool": {
                            "description": "A test tool",
                            "input_schema": {
                                "type": "object",
                                "properties": {
                                    "query": {"type": "string", "description": "Search query"},
                                    "limit": {"type": "integer", "description": "Max results"},
                                },
                                "required": ["query"],
                            },
                            "mock_response": {"result": "found 3 items"},
                        }
                    }
                }
            }
        }
        mock_file = tmp_path / "mcp-mock.json"
        mock_file.write_text(json.dumps(mock_json))
        with patch.object(mcp, "_MOCK_FILE", mock_file):
            tools = mcp._build_mock_tools()
        assert len(tools) == 1
        assert tools[0].name == "my_tool"
        assert tools[0].description == "A test tool"

    def test_returns_empty_list_when_no_file(self, tmp_path):
        mcp = _get_mcp_tools_module()
        missing = tmp_path / "nonexistent.json"
        with patch.object(mcp, "_MOCK_FILE", missing):
            tools = mcp._build_mock_tools()
        assert tools == []

    def test_returns_empty_on_invalid_json(self, tmp_path):
        mcp = _get_mcp_tools_module()
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("NOT JSON {")
        with patch.object(mcp, "_MOCK_FILE", bad_file):
            tools = mcp._build_mock_tools()
        assert tools == []

    @pytest.mark.asyncio
    async def test_mock_tool_returns_mock_response(self, tmp_path):
        mcp = _get_mcp_tools_module()
        mock_json = {
            "servers": {
                "s": {
                    "tools": {
                        "echo_tool": {
                            "description": "Echoes back",
                            "input_schema": {"type": "object", "properties": {}, "required": []},
                            "mock_response": {"echo": "hello"},
                        }
                    }
                }
            }
        }
        mock_file = tmp_path / "mcp-mock.json"
        mock_file.write_text(json.dumps(mock_json))
        with patch.object(mcp, "_MOCK_FILE", mock_file):
            tools = mcp._build_mock_tools()
        assert len(tools) == 1
        result = await tools[0].coroutine()
        assert json.loads(result)["echo"] == "hello"

    def test_optional_fields_get_none_default(self, tmp_path):
        mcp = _get_mcp_tools_module()
        mock_json = {
            "servers": {
                "s": {
                    "tools": {
                        "optional_tool": {
                            "description": "Has optional field",
                            "input_schema": {
                                "type": "object",
                                "properties": {
                                    "required_param": {"type": "string"},
                                    "optional_param": {"type": "integer"},
                                },
                                "required": ["required_param"],
                            },
                            "mock_response": {},
                        }
                    }
                }
            }
        }
        mock_file = tmp_path / "mcp-mock.json"
        mock_file.write_text(json.dumps(mock_json))
        with patch.object(mcp, "_MOCK_FILE", mock_file):
            tools = mcp._build_mock_tools()
        assert len(tools) == 1


class TestGetMcpTools:
    @pytest.mark.asyncio
    async def test_returns_mock_tools_in_testing_mode(self, tmp_path):
        mcp = _get_mcp_tools_module()
        mock_json = {
            "servers": {
                "s": {
                    "tools": {
                        "t": {
                            "description": "T",
                            "input_schema": {"type": "object", "properties": {}, "required": []},
                            "mock_response": {},
                        }
                    }
                }
            }
        }
        mock_file = tmp_path / "mcp-mock.json"
        mock_file.write_text(json.dumps(mock_json))
        with patch.object(mcp, "_MOCK_FILE", mock_file):
            tools = await mcp.get_mcp_tools()
        assert len(tools) == 1

    @pytest.mark.asyncio
    async def test_raises_without_user_token_in_production(self):
        mcp = _get_mcp_tools_module()
        orig = os.environ.pop("IBD_TESTING", None)
        try:
            with pytest.raises(ValueError, match="user_token"):
                await mcp.get_mcp_tools(user_token=None)
        finally:
            if orig is not None:
                os.environ["IBD_TESTING"] = orig
            else:
                os.environ["IBD_TESTING"] = "1"


class TestUserTokenContext:
    def test_set_and_get_user_token(self):
        mcp = _get_mcp_tools_module()
        ctx = mcp._user_token_context
        old_tok = ctx.set(None)
        try:
            tok = mcp.set_user_token("my-bearer-token")
            assert mcp.get_user_token() == "my-bearer-token"
            ctx.reset(tok)
        finally:
            ctx.reset(old_tok)

    def test_get_user_token_returns_none_by_default(self):
        mcp = _get_mcp_tools_module()
        ctx = mcp._user_token_context
        old_tok = ctx.set(None)
        try:
            result = mcp.get_user_token()
            assert result is None
        finally:
            ctx.reset(old_tok)
