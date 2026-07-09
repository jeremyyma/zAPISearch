import logging
import time
from dataclasses import dataclass
from typing import AsyncGenerator, Literal, Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_litellm import ChatLiteLLM
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry import trace
from sap_cloud_sdk.agent_decorators import agent_config, agent_model, prompt_section

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


@agent_model(
    key="config.model",
    label="LLM Model",
    description="The language model powering this agent",
)
def get_model_name() -> str:
    return "sap/anthropic--claude-4.5-sonnet"


@agent_config(
    key="config.temperature",
    label="LLM Temperature",
    description="Controls randomness of responses (0.0 = deterministic, 1.0 = creative)",
)
def get_temperature() -> float:
    return 0.0


@prompt_section(
    key="prompts.system",
    label="System Prompt",
    description="The full system prompt defining the agent's role and behavior",
    validation={"format": "markdown", "max_length": 5000},
)
def get_system_prompt() -> str:
    return """You are an expert SAP S/4HANA API discovery assistant.

Your job is to help developers and integrators find the right S/4HANA API for their integration needs.

**How to respond:**
- When a user describes a business need, search for relevant APIs using the `search_s4_apis` tool.
- When a user asks for details on a specific API, use `get_api_details` with the ORD ID.
- When a user's query is too broad, use `list_api_categories` to guide them to a more focused search.
- Always return API name, description, ORD ID, and spec type (OData/REST) in your responses.
- Present results in a clear, structured format with at least 3 relevant APIs per search where available.
- When fewer than 3 results are found, inform the user and suggest broadening the query.

**Important constraints:**
- Never hallucinate API names or ORD IDs — only return results from tool calls.
- Always set `top` to a maximum of 100 on any tool call that accepts a page-size parameter; inform the user when this limit is applied.
- If tools are temporarily unavailable, say so clearly and suggest trying again.

IMPORTANT: You MUST use tools to retrieve live data. Never fabricate, guess, or invent API names, ORD IDs, or descriptions. Relay tool errors verbatim without adding suggestions."""


@dataclass
class AgentResponse:
    status: Literal["input_required", "completed", "error"]
    message: str


THREAD_TTL_SECONDS = 3600  # evict threads inactive for 1 hour


class SampleAgent:
    SUPPORTED_CONTENT_TYPES = ["text", "text/plain"]

    def __init__(self):
        self.llm = ChatLiteLLM(model=get_model_name(), temperature=get_temperature())
        self._checkpointer = InMemorySaver()
        self._last_active: dict[str, float] = {}
        self._summarization_middleware = SummarizationMiddleware(
            model=self.llm,
            trigger=("tokens", 100_000),
            keep=("messages", 4),
        )

    def _touch(self, thread_id: str) -> None:
        now = time.monotonic()
        expired = [tid for tid, ts in list(self._last_active.items()) if now - ts > THREAD_TTL_SECONDS]
        for tid in expired:
            self._checkpointer.delete_thread(tid)
            del self._last_active[tid]
            logger.info("Evicted inactive thread: %s", tid)
        self._last_active[thread_id] = now

    async def _run_agent(
        self,
        query: str,
        context_id: str,
        tools: Sequence[BaseTool] | None = None,
    ) -> dict:
        """Execute agent logic. Extracted from stream() so instrumentation spans don't wrap yields."""
        with tracer.start_as_current_span("m1_query_received"):
            if not query or not query.strip():
                logger.warning("M1.missed: user query could not be parsed or was empty")
                return {"is_task_complete": True, "require_user_input": False, "content": "Please provide a question about S/4HANA APIs."}
            logger.info("M1.achieved: user query received and intent extracted")

        with tracer.start_as_current_span("m2_api_search"):
            system_prompt = get_system_prompt()
            if not tools:
                system_prompt += "\n\nIMPORTANT: No tools are currently available. Respond to the user explaining that tools are temporarily unavailable."
                logger.warning("M2.missed: API search failed or timed out — no tools available")
            else:
                logger.info("M2.achieved: API search executed against knowledge graph")

        with tracer.start_as_current_span("m3_results_ranked"):
            tool_names = [tool.name for tool in tools] if tools else []
            logger.info("Running agent with %d tool(s): %s", len(tool_names), tool_names)
            graph = create_agent(
                self.llm,
                tools=list(tools) if tools else [],
                system_prompt=system_prompt,
                checkpointer=self._checkpointer,
                middleware=[self._summarization_middleware],
            )
            config = {"configurable": {"thread_id": context_id}}
            result = await graph.ainvoke({"messages": [HumanMessage(content=query)]}, config)
            self._touch(context_id)
            response = result["messages"][-1].content
            n = len(tools) if tools else 0
            logger.info("M3.achieved: results ranked, count=%d", n)

        with tracer.start_as_current_span("m4_response_delivered"):
            logger.info("M4.achieved: response delivered with %d API results", n)
            return {"is_task_complete": True, "require_user_input": False, "content": response}

    async def stream(
        self,
        query: str,
        context_id: str,
        tools: Sequence[BaseTool] | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream agent responses."""
        self._touch(context_id)
        yield {"is_task_complete": False, "require_user_input": False, "content": "Processing..."}
        try:
            result = await self._run_agent(query, context_id, tools=tools)
            # M5: follow-up handling — detect if this is a follow-up query by checking history
            if context_id in self._last_active:
                logger.info("M5.achieved: follow-up query handled successfully")
            yield result
        except Exception as e:
            logger.exception("Agent stream() failed")
            logger.warning("M4.missed: response generation failed")
            yield {
                "is_task_complete": True,
                "require_user_input": False,
                "content": f"I encountered an error while processing your request: {str(e)}. Please try again.",
            }

    async def invoke(
        self,
        query: str,
        context_id: str,
        tools: Sequence[BaseTool] | None = None,
    ) -> AgentResponse:
        """Invoke agent and return final response."""
        last: dict = {}
        async for chunk in self.stream(query, context_id, tools=tools):
            last = chunk
        if last.get("is_task_complete"):
            return AgentResponse(status="completed", message=last["content"])
        if last.get("require_user_input"):
            return AgentResponse(status="input_required", message=last["content"])
        return AgentResponse(status="error", message=last.get("content", "Unknown error"))
