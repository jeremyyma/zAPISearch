# Specification: s4-api-discovery-agent

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-agent.md](../guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [x] Read the project input (`product-requirements-document.md`, `intent.md`)
- [x] Bootstrap agent code in `assets/s4-api-discovery-agent/` using skill `sap-agent-bootstrap` (invoke from inside `assets/s4-api-discovery-agent/`, use copy commands — do NOT create files manually)
- [x] Install dependencies, validate the agent starts and responds at `/.well-known/agent.json`

## API Discovery Integration

> No MCP server was found for the S/4HANA API catalog APIs. API spec files have been staged. Use Path A (mcp-translation-file) after implementation.

- [x] Download and save the Developer Hub Discovery Service OpenAPI spec (CF variant) to `specification/s4-api-discovery-agent/api-specs/developer-hub-discovery-cf.json`
  - Download URL provided by `sap_knowledge_graph_api_discovery`: Developer Hub - Discovery Service (CF) OpenAPI JSON
- [x] Download and save the Catalog Profile - Read EDMX spec to `specification/s4-api-discovery-agent/api-specs/catalog-profile.edmx`
  - ORD ID: `sap.s4:apiResource:OP_API_CATALOGPROFILE:v1`
- [x] Invoke `mcp-translation-file` skill for each downloaded spec to generate MCP translation files
  - If `mcp-translation-file` is unavailable, skip and proceed — agent will call the SAP Knowledge Graph tool directly
- [x] If translation files were generated, invoke `setup-solution` to create MCP server assets

## Agent Implementation

### R1 — Natural Language API Search Tool

- [x] Implement a tool `search_s4_apis(query: str) -> list[dict]` in `app/tools/search_s4_apis.py`
  - Calls the SAP Knowledge Graph API discovery capability (via MCP tool or internal search logic)
  - Returns a list of dicts: `{name, description, ord_id, api_type, spec_available}`
  - Returns at minimum 3 results when relevant APIs exist; returns empty list with message when none match
  - Limit results to top 10 per call to prevent context overflow
- [x] Register `search_s4_apis` tool in agent tool list

### R2 — API Detail Retrieval Tool

- [x] Implement a tool `get_api_details(ord_id: str) -> dict` in `app/tools/get_api_details.py`
  - Accepts an ORD ID string
  - Returns: `{name, description, ord_id, api_type, spec_type, spec_download_url}`
  - If no detail found, returns a structured error dict with message
- [x] Register `get_api_details` tool in agent tool list

### R3 — Catalog Browse Tool

- [x] Implement a tool `list_api_categories() -> list[str]` in `app/tools/list_api_categories.py`
  - Returns a list of available API categories/domains in S/4HANA
  - Used to help users refine their search when first query is too broad
- [x] Register `list_api_categories` tool in agent tool list

### Agent System Prompt

- [x] Write system prompt in `app/agent.py` `@prompt_section` using the following content:
  - You are an expert SAP S/4HANA API discovery assistant.
  - Help developers and integrators find the right S/4HANA API for their integration needs.
  - When a user describes a business need, search for relevant APIs using `search_s4_apis`.
  - When a user asks for details on a specific API, use `get_api_details` with the ORD ID.
  - When a user's query is too broad, use `list_api_categories` to guide them.
  - Always return API name, description, ORD ID, and spec type (OData/REST) in your responses.
  - Never hallucinate API names or ORD IDs — only return results from tool calls.
  - Always set `top` to a maximum of 100 on any tool call that accepts a page-size parameter.
  - When fewer than 3 results are found, inform the user and suggest broadening the query.

## Business Step Instrumentation

- [x] Instrument M1 (User Query Received) in the agent's input handling:
  - Log: `M1.achieved: user query received and intent extracted`
  - Log on failure: `M1.missed: user query could not be parsed or was empty`
  - Add OpenTelemetry span: `m1_query_received`
- [x] Instrument M2 (API Search Executed) in `search_s4_apis` tool:
  - Log: `M2.achieved: API search executed against knowledge graph`
  - Log on failure: `M2.missed: API search failed or timed out`
  - Add OpenTelemetry span: `m2_api_search`
- [x] Instrument M3 (Results Ranked and Filtered) after search returns results:
  - Log: `M3.achieved: results ranked, count={n}`
  - Log on failure: `M3.missed: ranking step skipped or produced no output`
  - Add OpenTelemetry span: `m3_results_ranked`
- [x] Instrument M4 (Response Delivered) before streaming response to user:
  - Log: `M4.achieved: response delivered with {n} API results`
  - Log on failure: `M4.missed: response generation failed`
  - Note: Extract business logic from `stream()` into `_run_agent()` helper; instrument `_run_agent()` — never wrap `yield` in a span context manager
- [x] Instrument M5 (Follow-up Handled) when agent processes a follow-up query:
  - Log: `M5.achieved: follow-up query handled successfully`
  - Log on failure: `M5.missed: follow-up query not recognized or not handled`
  - Add OpenTelemetry span: `m5_followup`
- [x] Verify `auto_instrument()` is called at top of `main.py` before any AI framework imports

## MCP Mock & Solution Wiring

- [x] If `mcp-translation-file` produced new MCP assets, invoke `mcp-mock-config` skill to generate `mcp-mock.json`
- [x] If no MCP server was created (skill unavailable), manually create a minimal `mcp-mock.json` with mock responses for `search_s4_apis`, `get_api_details`, and `list_api_categories`
- [x] Add MCP server dependency to `assets/s4-api-discovery-agent/asset.yaml` under `requires` for each MCP server used

## Testing

- [x] `conftest.py` only sets `IBD_TESTING=true`
- [x] Write unit test for `search_s4_apis` tool — mock MCP/tool response; verify returns list of dicts with required fields; run immediately after writing
- [x] Write unit test for `get_api_details` tool — mock MCP/tool response; verify returns dict with name, description, ord_id; run immediately after writing
- [x] Write unit test for `list_api_categories` tool — mock response; verify returns non-empty list of strings; run immediately after writing
- [x] Write one integration test: user asks "I need to read purchase orders from S/4HANA, which API should I use?" — mock LLM to call `search_s4_apis` and return a canned result; verify structured response with at least one API entry
- [x] Run `pytest` from `assets/s4-api-discovery-agent/` (no args) — if coverage < 70%, add tests
- [x] Verify `assets/s4-api-discovery-agent/app/agent.py` has exactly 3 decorated functions — run `grep -c "^@agent_model\|^@agent_config\|^@prompt_section" assets/s4-api-discovery-agent/app/agent.py` and confirm it returns 3
- [ ] Run `pytest` again from `assets/s4-api-discovery-agent/` to generate final `test_report.json`
- [x] Verify `test_report.json` exists in `assets/s4-api-discovery-agent/`

- [x] Delete the template runtime skill: `rm -rf assets/s4-api-discovery-agent/app/skills/template-skill/`
