"""Sample: Multi-tier handoff workflow with specialist-to-specialist routing.

This sample demonstrates advanced handoff routing where specialist agents can hand off
to other specialists, enabling complex multi-tier workflows. Unlike the simple handoff
pattern (only the triage agent hands off), specialists here can delegate to other specialists
without returning control to the user until the specialist chain completes.

Routing Pattern:
    User → Triage → Specialist A → Specialist B → Back to User

This pattern is useful for complex support scenarios where different specialists need
to collaborate or escalate to each other before returning to the user. For example:
    - Replacement agent needs shipping info → hands off to delivery agent
    - Technical support needs billing info → hands off to billing agent
    - Level 1 support escalates to Level 2 → hands off to escalation agent

Configuration uses `.add_handoff()` to explicitly define the routing graph.
"""

import asyncio
import os
from collections.abc import AsyncIterable

from agent_framework import (
    Agent,
    AgentResponseUpdate,
    ChatContext,
    Message,
    WorkflowEvent,
    WorkflowRunState,
    chat_middleware,
)
from agent_framework.orchestrations import HandoffBuilder, HandoffAgentUserRequest
from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

load_dotenv()


@chat_middleware
async def end_with_user_turn(context: ChatContext, call_next) -> None:
    """Make sure the request to the model ends with a user message.

    After a handoff, the conversation the next agent gets can end with the
    previous agents' turns - assistant messages. OpenAI answers them. A local
    server (llama.cpp, Unsloth) does not: one last assistant message is text to
    CONTINUE (the agent replies with nothing), and two or more fail with
    "Cannot have 2 or more assistant messages at the end of the list".
    A user turn at the end fixes both. It is a new list, so the extra message
    stays in this one request.
    """
    if context.messages and context.messages[-1].role == "assistant":
        context.messages = [
            *context.messages,
            Message(role="user", contents=["It is your turn now. Reply to the conversation above."]),
        ]
    await call_next()


def create_agents(chat_client: OpenAIChatCompletionClient):
    """Create triage and specialist agents with multi-tier handoff capabilities.

    Returns:
        Tuple of (triage_agent, replacement_agent, delivery_agent, billing_agent)
    """
    triage = Agent(
        instructions=(
            "You are a customer support triage agent. Assess the user's issue and route appropriately:\n"
            "- For product replacement issues: call handoff_to_replacement_agent\n"
            "- For delivery/shipping inquiries: call handoff_to_delivery_agent\n"
            "- For billing/payment issues: call handoff_to_billing_agent\n"
            "Be concise and friendly."
        ),
        name="triage_agent",
        client=chat_client,
        require_per_service_call_history_persistence=True,
    )

    replacement = Agent(
        instructions=(
            "You handle product replacement requests. Ask for order number and reason for replacement.\n"
            "If the user also needs shipping/delivery information, call handoff_to_delivery_agent to "
            "get tracking details. Otherwise, process the replacement and confirm with the user.\n"
            "Be concise and helpful."
        ),
        name="replacement_agent",
        client=chat_client,
        require_per_service_call_history_persistence=True,
    )

    delivery = Agent(
        instructions=(
            "You handle shipping and delivery inquiries. Provide tracking information, estimated "
            "delivery dates, and address any delivery concerns.\n"
            "If billing issues come up, call handoff_to_billing_agent.\n"
            "Be concise and clear."
        ),
        name="delivery_agent",
        client=chat_client,
        require_per_service_call_history_persistence=True,
    )

    billing = Agent(
        instructions=(
            "You handle billing and payment questions. Help with refunds, payment methods, "
            "and invoice inquiries. Be concise."
        ),
        name="billing_agent",
        client=chat_client,
        require_per_service_call_history_persistence=True,
    )

    return triage, replacement, delivery, billing


async def _drain(stream: AsyncIterable[WorkflowEvent]) -> list[WorkflowEvent]:
    """Collect all events from an async stream into a list."""
    return [event async for event in stream]


def _handle_events(events: list[WorkflowEvent]) -> list[WorkflowEvent]:
    """Process workflow events and extract pending user input requests."""
    requests: list[WorkflowEvent] = []

    # Each agent streams its reply as AgentResponseUpdate chunks ("output" events).
    # Join the chunks of one reply (same message_id - in a handoff workflow the
    # response_id is None) to print who said what, in order.
    # Updates with no text (handoff tool calls, usage) are skipped.
    replies: dict[str, tuple[str | None, list[str]]] = {}
    for event in events:
        if event.type == "output" and isinstance(event.data, AgentResponseUpdate):
            update = event.data
            if update.text and update.message_id:
                replies.setdefault(update.message_id, (update.author_name, []))[1].append(update.text)
    if replies:
        print("=== Agent replies ===")
        for author, chunks in replies.values():
            print(f"- {author}: {''.join(chunks).strip()}")
        print("=====================")

    for event in events:
        if event.type == "status" and event.state in {
            WorkflowRunState.IDLE,
            WorkflowRunState.IDLE_WITH_PENDING_REQUESTS,
        }:
            print(f"[status] {event.state.name}")

        elif event.type == "request_info":
            if isinstance(event.data, HandoffAgentUserRequest):
                _print_handoff_request(event.data)
            requests.append(event)

    return requests


def _print_handoff_request(request: HandoffAgentUserRequest) -> None:
    """Display a user input request with conversation context."""
    print("\n=== User Input Requested ===")
    # Show the agent's response
    response = request.agent_response
    if response.messages:
        messages_with_text = [msg for msg in response.messages if msg.text.strip()]
        print(f"Last {len(messages_with_text)} messages:")
        for message in messages_with_text[-5:]:  # Show last 5 for brevity
            speaker = message.author_name or message.role
            text = message.text[:100] + "..." if len(message.text) > 100 else message.text
            print(f"  {speaker}: {text}")
    print("============================")


async def main() -> None:
    """Demonstrate specialist-to-specialist handoffs in a multi-tier support scenario.

    This sample shows:
    1. Triage agent routes to replacement specialist
    2. Replacement specialist hands off to delivery specialist
    3. Delivery specialist can hand off to billing if needed
    4. All transitions are seamless without returning to user until complete

    The workflow configuration explicitly defines which agents can hand off to which others:
    - triage_agent → replacement_agent, delivery_agent, billing_agent
    - replacement_agent → delivery_agent, billing_agent
    - delivery_agent → billing_agent
    """
    # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    chat_client = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
        middleware=[end_with_user_turn],
    )
    triage, replacement, delivery, billing = create_agents(chat_client)

    # Configure multi-tier handoffs using fluent add_handoff() API
    # This allows specialists to hand off to other specialists
    workflow = (
        HandoffBuilder(
            name="multi_tier_support",
            participants=[triage, replacement, delivery, billing],
        )
        .with_start_agent(triage)
        .add_handoff(
            triage, [replacement, delivery, billing]
        )  # Triage can route to any specialist
        .add_handoff(
            replacement, [delivery, billing]
        )  # Replacement can delegate to delivery or billing
        .add_handoff(delivery, [billing])  # Delivery can escalate to billing
        # Termination condition: Stop when more than 4 user messages exist.
        # This allows agents to respond to the 4th user message before the 5th triggers termination.
        # In this sample: initial message + 3 scripted responses = 4 messages, then 5th message ends workflow.
        .with_termination_condition(
            lambda conv: sum(1 for msg in conv if msg.role == "user") > 4
        )
        .build()
    )

    # Scripted user responses simulating a multi-tier handoff scenario
    # Note: The initial workflow.run(..., stream=True) call sends the first user message,
    # then these scripted responses are sent in sequence (total: 4 user messages).
    # A 5th response triggers termination after agents respond to the 4th message.
    scripted_responses = [
        "I need help with order 12345. I want a replacement and need to know when it will arrive.",
        "The item arrived damaged. I'd like a replacement shipped to the same address.",
        "Great! Can you confirm the shipping cost won't be charged again?",
        "Thank you!",  # Final response to trigger termination after billing agent answers
    ]

    print("\n" + "=" * 80)
    print("SPECIALIST-TO-SPECIALIST HANDOFF DEMONSTRATION")
    print("=" * 80)
    print(
        "\nScenario: Customer needs replacement + shipping info + billing confirmation"
    )
    print("Expected flow: User → Triage → Replacement → Delivery → Billing → User")
    print("=" * 80 + "\n")

    # Start workflow with initial message
    print(
        "[User]: I need help with order 12345. I want a replacement and need to know when it will arrive.\n"
    )
    events = await _drain(
        workflow.run(
            "I need help with order 12345. I want a replacement and need to know when it will arrive.",
            stream=True,
        )
    )
    pending_requests = _handle_events(events)

    # Process scripted responses
    response_index = 0
    while pending_requests and response_index < len(scripted_responses):
        user_response = scripted_responses[response_index]
        print(f"\n[User]: {user_response}\n")

        responses = {req.request_id: HandoffAgentUserRequest.create_response(user_response) for req in pending_requests}
        events = await _drain(workflow.run(stream=True, responses=responses))
        pending_requests = _handle_events(events)

        response_index += 1

    """
    Sample Output (Gemma 4 26B in Unsloth, MAF 1.26 - replies cut with "..."):

    [User]: I need help with order 12345. I want a replacement and need to know when it will arrive.

    === Agent replies ===
    - triage_agent: I'd be happy to help you with that! Since you're looking for a replacement, I'll connect you w...
    - replacement_agent: I can certainly help you with order 12345. To get started with the replacement, could you...
    - delivery_agent: To help you with order 12345, could you please let me know the reason for the replacement? ...
    =====================

    === User Input Requested ===
    Last 1 messages:
      delivery_agent: To help you with order 12345, could you please let me know the reason for the replacement? ...
    ============================
    [status] IDLE_WITH_PENDING_REQUESTS

    ...

    [User]: Great! Can you confirm the shipping cost won't be charged again?

    === Agent replies ===
    - billing_agent: I can confirm that you will **not** be charged again for the item or the shipping. Since this...
    =====================
    ...
    [User]: Thank you!

    [status] IDLE
    """  # noqa: E501


if __name__ == "__main__":
    asyncio.run(main())
