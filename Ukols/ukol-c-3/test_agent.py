import pytest
from agents import Agent, RunConfig, Runner
from agents.testing import ScriptedModel, assistant_message, function_call

from tools import calculate


@pytest.mark.asyncio
async def test_agent_executes_tool_and_returns_final_answer():
    model = ScriptedModel(
        [
            [
                function_call(
                    "calculate",
                    {"a": 3, "b": 7, "operation": "multiply"},
                    call_id="call_1",
                )
            ],
            [assistant_message("3 x 7 = 21.")],
        ]
    )

    agent = Agent(
        name="Test Product Assistant",
        model=model,
        instructions="Use the calculator for calculations.",
        tools=[calculate],
    )

    result = await Runner.run(
        agent,
        "Kolik je 3 krat 7?",
        run_config=RunConfig(tracing_disabled=True),
    )

    assert result.final_output == "3 x 7 = 21."
    assert len(model.calls) == 2
    assert model.last_call is not None
    assert any(
        item.get("type") == "function_call_output"
        for item in model.last_call.input
    )
    model.assert_complete()
