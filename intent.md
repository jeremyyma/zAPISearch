# S/4HANA API Discovery Agent

AI agent that helps developers and integrators discover APIs available in SAP S/4HANA systems using natural language.

## Business challenge

Developers and integration architects need to find relevant APIs in SAP S/4HANA systems quickly. Searching through API catalogs manually is time-consuming and requires deep technical knowledge. An AI agent should allow users to describe what they need in plain language and receive relevant API recommendations with details.

## Key Milestones

1. **User Query Received** – Agent receives a natural language question about an S/4HANA API need
2. **API Search Executed** – Agent queries the SAP Business Knowledge Graph / API catalog for relevant APIs
3. **Results Ranked & Filtered** – Agent scores and filters APIs by relevance to the query
4. **Response Delivered** – Agent returns a structured list of matching APIs with descriptions, ORD IDs, and links
5. **Follow-up Handled** – Agent answers refinement questions or drills into a specific API on request

## Business Architecture (RBA)

### End-to-End Process

Governance (Manage Information Technology)

### Process Hierarchy

```
Governance (E2E)
└── Manage Information Technology (generic)
    └── Develop or acquire IT services (generic) [BPS-457]
        └── Acquire IT infrastructure and solutions
        └── Develop IT Solutions
```

### Summary

The challenge maps to the "Develop or acquire IT services" sub-process within the Governance E2E, as teams building integrations or extensions need to discover and select the right APIs — a step in acquiring or developing IT solutions using S/4HANA capabilities.

## Fit Gap Analysis

| Requirement (business) | Standard asset(s) found | API ORD ID | MCP Server ORD ID | MCP Server Version | Gap? | Notes / assumptions |
| ---------------------- | ----------------------- | ---------- | ----------------- | ------------------ | ---- | ------------------- |
| Discover S/4HANA APIs via natural language | SAP API Business Hub / Developer Hub Discovery Service | — | — | — | Yes | No MCP server found; custom AI agent required |
| Search API catalog by keyword/category | SAP Developer Hub – Discovery Service (CF/Neo) | — | — | — | Partial | OData/REST APIs exist but no MCP wrapper |
| Read catalog profiles and types | Catalog Profile – Read | `sap.s4:apiResource:OP_API_CATALOGPROFILE:v1` | — | — | Partial | API available; agent must call it directly |
| IT architecture governance context | SAP LeanIX Application Portfolio Management | — | — | — | No | Covered by LeanIX; optional enrichment |

### Key findings

- No MCP server exists for S/4HANA API catalog/discovery APIs — the agent must call them directly.
- SAP provides Developer Hub Discovery Service (OData, CF and Neo variants) suited as the agent's data source.
- The Catalog Profile and Catalog Type APIs are available in S/4HANA OP and can supplement discovery results.
- SAP LeanIX covers IT architecture governance but is optional enrichment for this use case.
- A custom AI Agent is the right solution category — open-ended reasoning and dynamic tool use are required.
- The SAP Business Accelerator Hub knowledge graph is a strong candidate for the agent's primary search backend.

## Recommendations

### S/4HANA API Discovery AI Agent

#### Executive Summary

Pro-code Python AI agent answering natural language API queries against S/4HANA.

#### Recommended Solution

A Python-based AI agent (A2A protocol) that accepts natural language questions about S/4HANA APIs and returns relevant results. The agent uses the SAP Business Knowledge Graph and Developer Hub Discovery Service as data sources, calls catalog APIs directly, ranks results by relevance, and surfaces API names, ORD IDs, descriptions, and links.

#### Recommended solution category

AI Agent

#### Intent fit
85%
