"""The deep agent: a grid data analyst that writes Python and runs it in a sandbox.

    write_todos   - the plan (TodoListMiddleware). Here it is real: the next step depends on what
                    the last script found (which district, then which
                    transformer, then which meters)
    write_file    - /workspace/*.py, INSIDE the sandbox
    execute       - `python step1.py`, INSIDE the sandbox
    the answer    - response_format=Analysis

The files:
    everything      the sandbox (sandbox.py): the data, the scripts, the charts
    /large_tool_results/, /conversation_history/
                    the run's state - deepagents offloads big tool results
                    there, and the sandbox user may not write to /
"""

from typing import Literal

from deepagents import GeneralPurposeSubagentProfile, HarnessProfile, create_deep_agent, register_harness_profile
from deepagents.backends import CompositeBackend, StateBackend
from langchain.agents.middleware import TodoListMiddleware, ToolCallLimitMiddleware, wrap_tool_call
from langchain.agents.structured_output import ToolStrategy
from pydantic import BaseModel, Field

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from model import MODEL_ALIAS, get_model, retry_runaway


class Cause(BaseModel):
    kind: Literal["missing_readings", "suspected_tampering", "technical_losses", "other"] = Field(description=(
        "missing_readings: meters that sent no readings, so their energy was not counted. "
        "suspected_tampering: a meter that reports much less than before while the load did not drop. "
        "technical_losses: losses of cables and transformers, for example more load in cold weather. "
        "other: anything else."
    ))
    what: str = Field(description="One or two sentences: what happened, with the numbers you measured")
    meters: list[str] = Field(default_factory=list, description="The meter ids, if the cause is in single meters")
    transformer: str | None = Field(default=None, description="The transformer id, if the cause is under one transformer")
    since: str | None = Field(default=None, description="The first day, YYYY-MM-DD, if you found it")
    kwh: float | None = Field(default=None, description=(
        "How many kWh of the month's EXTRA loss this cause explains. Missing readings: the energy those "
        "meters would have reported. A meter that reports too little: how much less than its normal use. "
        "Technical losses: the extra loss from the higher load."))


class Analysis(BaseModel):
    answer: str = Field(description="3 to 5 sentences for the head of grid operations")
    district: str = Field(description="The district the question is about, for example D4")
    month: str = Field(description="The month the question is about, YYYY-MM")
    loss_pct: float = Field(description="The loss of that district in that month, in % of the energy that went in")
    baseline_loss_pct: float = Field(description="The mean of the 9 monthly loss values of the same district, January to September, in % "
                                   "(add the 9 values, divide by 9) - not one month, not the median")
    causes: list[Cause] = Field(default_factory=list)
    charts: list[str] = Field(default_factory=list, description="The PNG files you made, for example /workspace/charts/loss_by_month.png")


PROMPT = """You are a data analyst at Beskydy Grid, a power distribution company. You answer one question
about grid losses with Python. You work in a sandbox: write scripts with write_file and run them with
execute. Python 3.12 with pandas, matplotlib and gridlib is installed. There is no internet.

The data is in /workspace/data/ - read /workspace/data/README.md first. It also lists gridlib:
tested functions for the loss per month, the baseline, missing readings and changes in use.
Use them - do not compute these yourself.

How to work:
1. Make a plan with write_todos. Change it when a result shows you where to look next.
2. Write small scripts in /workspace/ and run them, for example `python /workspace/step1.py`.
   Print short tables (.head(15)), never whole data frames.
3. Go from the district to the transformers to the single meters. Check the weather too.
   There are two kinds of non-technical loss, and each meter belongs to at most one:
   - missing_readings: the meter sent NO reading on some days (gridlib.missing_readings)
   - suspected_tampering: the meter DID report, but much less than its normal use (gridlib.usage_change)
4. Save 1 or 2 charts as PNG in /workspace/charts/. A chart script that ran with exit code 0 is done.
5. Return the Analysis. Every number in it must come from a script you ran. For each cause, list
   its meters and take kwh from gridlib: kwh_not_counted or kwh_less, summed over its meters.
   The causes together should explain gridlib.extra_loss_kwh - not more.

A script that worked is finished: never write a _v2 of it. You have 30 tool calls."""

DATA_README = """# The data (Beskydy Grid, 2026-01-01 to 2026-10-31, one row per day)

- feeders.csv: date, district, energy_in_kwh - the energy that went INTO the district (substation meter)
- meters.csv: date, meter_id, kwh - what each customer meter REPORTED. Empty kwh = no reading arrived
- meters_info.csv: meter_id, district, transformer, customer_type
- weather.csv: date, temp_c - the daily mean temperature

meters.csv has no district column: join it with meters_info.csv on meter_id, then keep
the meters of ONE district. A loss below 0 % or above 30 % means the script is wrong.

## gridlib - `import gridlib as g`

Each function returns a pandas DataFrame (or a number). Month = "YYYY-MM".

- g.monthly_loss(district) - per month: energy_in_kwh, reported_kwh, loss_kwh, loss_pct, missing_readings
- g.baseline_pct(district, month) - the mean monthly loss % from January to the month before
- g.extra_loss_kwh(district, month) - the loss above the baseline, in kWh: what the causes must explain
- g.by_transformer(district, month) - per transformer: meters, missing_readings, reported_kwh, change_pct
- g.missing_readings(district, month) - per meter with gaps: transformer, missing_days, first_missing_day, kwh_not_counted
- g.usage_change(district, month) - per meter, on the days it DID report: customer_type, change_pct, kwh_less, first_low_day
- g.meters(district) - the raw rows of one district, joined with meters_info; g.weather() - the temperatures
"""

# No sub-agents in this job: drop the general-purpose one, and with it the `task` tool.
register_harness_profile(
    f"openai:{MODEL_ALIAS}",
    HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)),
)


@wrap_tool_call
def run_what_you_wrote(request, handler):
    """The 26B writes a script, then the next one, and never runs the first: 12 writes in a row
    in one run. A written script is worth nothing until it runs, so the tool result says so."""
    result = handler(request)
    path = request.tool_call["args"].get("file_path", "")
    if request.tool_call["name"] == "write_file" and path.endswith(".py") and "rror" not in str(result.content):
        result.content = f"{result.content}\nNext: run it with `execute` - python {path}"
    return result


def build_agent(sandbox):
    return create_deep_agent(
        model=get_model(),
        system_prompt=PROMPT,
        # execute always goes to the DEFAULT backend - so the sandbox is the default
        backend=CompositeBackend(
            default=sandbox,
            routes={"/large_tool_results/": StateBackend(), "/conversation_history/": StateBackend()},
        ),
        response_format=ToolStrategy(Analysis),
        middleware=[
            # deepagents 0.7 no longer adds write_todos by itself. This job needs a plan.
            TodoListMiddleware(),
            retry_runaway,                 # model.py: a reply that looped gets one more try
            run_what_you_wrote,            # write_file of a .py: the result says "now run it"
            # a budget that code sets, not the model: 30 tool calls per turn, then the turn ends.
            # The 26B writes check_v2.py ... check_v20.py of one script; this is where it stops.
            # main.py then asks for the Analysis with what the agent has found.
            ToolCallLimitMiddleware(run_limit=30, exit_behavior="end"),
        ],
        # within one run: main.py sends the agent back once if its causes do not add up.
        # A checkpoint can carry code, so it may load only the classes named here.
        checkpointer=InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=[("analyst", "Analysis"), ("analyst", "Cause")])),
        name="grid-analyst",
    )
