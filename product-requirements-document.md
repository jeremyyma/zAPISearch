# Product Requirements Document (PRD)

**Title:** S/4HANA API Discovery Agent  
**Date:** 2026-07-09  
**Owner:** TBD  
**Solution Category:** AI Agent

## Product Purpose & Value Proposition

**Elevator Pitch:**  
Developers and integration specialists waste hours manually browsing SAP API catalogs to find the right S/4HANA API. This agent lets them describe what they need in plain language and instantly returns relevant, ranked API results.

**Business Need:**  
There is no conversational interface to the SAP S/4HANA API catalog. Users must navigate the SAP Business Accelerator Hub manually, requiring deep knowledge of API naming conventions and product areas. An AI agent removes this barrier.

**Expected Value:**  
- Reduce time to identify a relevant API from hours to minutes
- Lower onboarding effort for new developers integrating with S/4HANA
- Increase adoption of standard SAP APIs over custom workarounds

**Product Objectives (Prioritized):**
1. Allow users to describe an integration need in natural language and receive relevant API recommendations
2. Provide enough detail per API (name, description, ORD ID, spec link) to make an informed selection
3. Support follow-up questions to refine or drill into a specific API

## Requirements

### Must-Have Requirements

**R1**: Natural Language API Search

- **User Story**: As a developer, I need to describe what I want to integrate so that the agent returns a ranked list of relevant S/4HANA APIs.
- **Acceptance Criteria**:
  - Given a natural language query, when submitted to the agent, then at least 3 relevant APIs are returned with name, description, and ORD ID.
- **Priority Rank**: 1

**R2**: API Detail Retrieval

- **User Story**: As a developer, I need to see key details for each API so that I can decide whether it fits my use case without leaving the conversation.
- **Acceptance Criteria**:
  - Given an API result, when the user asks for more detail, then the agent returns description, spec type (OData/REST), and a link to the spec file.
- **Priority Rank**: 2

**R3**: Follow-up Refinement

- **User Story**: As a developer, I need to refine my search results so that I can narrow down the list to the most applicable API.
- **Acceptance Criteria**:
  - Given prior search results, when the user asks a follow-up question, then the agent filters or re-ranks results accordingly.
- **Priority Rank**: 3

## Solution Architecture

**Architecture Overview:**  
A Python-based AI Agent (A2A protocol) running on SAP BTP. The agent receives natural language questions, queries the SAP Business Knowledge Graph and Developer Hub Discovery Service, ranks results, and returns structured API recommendations.

**Key Components:**

- **AI Agent (Python)**: Core reasoning engine; handles intent parsing, tool orchestration, and response generation
- **SAP Knowledge Graph Tool**: Primary API search backend via `sap_knowledge_graph_api_discovery`
- **Developer Hub Discovery API**: OData service for supplementary catalog lookups (CF and Neo variants)
- **Catalog Profile API**: `sap.s4:apiResource:OP_API_CATALOGPROFILE:v1` — reads catalog profile metadata

**Integration Points:**

- SAP Business Accelerator Hub / Knowledge Graph: read-only, on-demand per user query
- Developer Hub Discovery Service (OData, CF): read-only catalog browsing

### Agent Extensibility & Instrumentation

**Agent Extensibility:**
- The agent exposes extension points for adding new API data sources (e.g., additional SAP product catalogs)
- The tool list is configurable — new MCP servers can be registered without rewriting core logic
- Response formatting is decoupled from search logic to allow UI embedding in future

**Business Step Instrumentation:**
- All five business milestones (see Milestones section) must emit structured log statements
- Log pattern: `[MILESTONE_ID].[achieved|missed]: [description]`
- Logs must be emitted to standard output for OpenTelemetry collection

### Automation & Agent Behaviour

**Automation Level:** Autonomous agent

**Actions the system performs without human approval:**
- Query SAP API catalog and Knowledge Graph
- Rank and filter API results
- Return structured API recommendations

**Actions that require human review or approval:**
- None (read-only, advisory agent)

**Model or engine used:** LLM via SAP Generative AI Hub

**Knowledge & data sources accessed:**
- SAP Business Knowledge Graph (read-only)
- SAP Developer Hub Discovery Service (read-only OData)
- SAP Catalog Profile API (read-only OData)

**Tools or connectors invoked:**
- `sap_knowledge_graph_api_discovery`: searches SAP API catalog by business use case (read-only)
- Developer Hub Discovery OData: supplementary catalog lookup (read-only)

**Guardrails & fail-safes:**
- Agent is strictly read-only; no write actions are permitted
- If no APIs are found, the agent responds with a clear no-results message and suggests rephrasing
- If the Knowledge Graph is unavailable, fall back to Developer Hub Discovery Service

## Milestones

### M1: User Query Received

- **Description**: Agent receives and parses a natural language question about an S/4HANA API need
- **Achieved when**: Input is validated and intent is extracted successfully
- **Log on achievement**: `M1.achieved: user query received and intent extracted`
- **Log on miss**: `M1.missed: user query could not be parsed or was empty`

### M2: API Search Executed

- **Description**: Agent calls the SAP Knowledge Graph and/or Discovery Service with the parsed intent
- **Achieved when**: At least one tool call returns a response (even empty)
- **Log on achievement**: `M2.achieved: API search executed against knowledge graph`
- **Log on miss**: `M2.missed: API search failed or timed out`

### M3: Results Ranked and Filtered

- **Description**: Agent scores and filters the raw API results by relevance to the original query
- **Achieved when**: A ranked list of APIs (or empty set) is produced
- **Log on achievement**: `M3.achieved: results ranked, count={n}`
- **Log on miss**: `M3.missed: ranking step skipped or produced no output`

### M4: Response Delivered

- **Description**: Agent returns the structured API list to the user with names, descriptions, and ORD IDs
- **Achieved when**: Response is sent to the user
- **Log on achievement**: `M4.achieved: response delivered with {n} API results`
- **Log on miss**: `M4.missed: response generation failed`

### M5: Follow-up Handled

- **Description**: Agent answers a refinement question or drills into a specific API on request
- **Achieved when**: Follow-up is processed and a refined response is returned
- **Log on achievement**: `M5.achieved: follow-up query handled successfully`
- **Log on miss**: `M5.missed: follow-up query not recognized or not handled`
