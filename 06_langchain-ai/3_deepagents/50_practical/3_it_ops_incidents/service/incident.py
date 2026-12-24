"""The incident agent: one alert in, an investigation, maybe a rollback, one report out.

    skills     the runbooks in ./skills/ - the agent reads one when the alert needs it
    memory     /memories/AGENTS.md in a LangGraph store (Postgres in the cluster): what
               earlier incidents taught. It is in the prompt of every run, and the agent
               adds to it at the end of one.
    context    IncidentContext - WHICH namespace and Deployment. Code sets it per run,
               the tools read it, the model cannot change it.
    interrupt  rollback_deployment waits for a person: approve or reject.

The cluster rights are the ServiceAccount's (cluster.py, k8s/rbac.yaml).
"""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from deepagents import FilesystemPermission, GeneralPurposeSubagentProfile, HarnessProfile, create_deep_agent, register_harness_profile
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend, StoreBackend
from langchain.agents.middleware import ToolCallLimitMiddleware, wrap_model_call, wrap_tool_call
from langchain_core.messages import SystemMessage, ToolMessage
from langchain.agents.structured_output import ToolStrategy
from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

import cluster
from model import MODEL_ALIAS, get_model, retry_runaway

HERE = Path(__file__).parent
MEMORY_FILE = "/memories/AGENTS.md"     # the agent's own lessons - the agent writes it
RULES_FILE = "/memories/RULES.md"       # the team's rules - only code writes it, from a person's note
MEMORY_NAMESPACE = ("sre-agent", "memory")   # one memory for this agent, across all incidents
MEMORY_START = """# What the incident agent learned in sre-demo

(nothing yet)
"""


RULES_START = """# Team rules for sre-demo - from the notes of the on-call engineers

(none yet)
"""


@dataclass
class IncidentContext:
    incident_id: str
    namespace: str = "sre-demo"
    deployment: str = "checkout"


# --- the tools: cluster.py, with the namespace from the context ------------------

@tool
def list_pods(runtime: ToolRuntime[IncidentContext]) -> str:
    """The pods of the app: revision, state, ready, restarts, age."""
    return cluster.list_pods(runtime.context.namespace, runtime.context.deployment)


@tool
def deployment_status(runtime: ToolRuntime[IncidentContext]) -> str:
    """The Deployment: current revision, wanted/ready/up-to-date pods, conditions."""
    return cluster.deployment_status(runtime.context.namespace, runtime.context.deployment)


@tool
def pod_details(pod: str, runtime: ToolRuntime[IncidentContext]) -> str:
    """One pod: image, waiting reason and message, the exit code of the last run."""
    return cluster.pod_details(runtime.context.namespace, pod)


@tool
def pod_logs(pod: str, runtime: ToolRuntime[IncidentContext], previous: bool = False) -> str:
    """The last 30 log lines of a pod. previous=true: the run before, the one that crashed."""
    return cluster.pod_logs(runtime.context.namespace, pod, previous=previous)


@tool
def events(runtime: ToolRuntime[IncidentContext]) -> str:
    """The last 15 events in the namespace, oldest first."""
    return cluster.events(runtime.context.namespace)


@tool
def rollout_history(runtime: ToolRuntime[IncidentContext]) -> str:
    """Every revision of the Deployment: change-cause, image, ready pods, which one is current."""
    return cluster.rollout_history(runtime.context.namespace, runtime.context.deployment)


@tool
def revision_diff(from_revision: int, to_revision: int, runtime: ToolRuntime[IncidentContext]) -> dict:
    """What changed in the pod template between two revisions: image, env values, args."""
    return cluster.revision_diff(runtime.context.namespace, runtime.context.deployment, from_revision, to_revision)


@tool
def rollback_deployment(to_revision: int, reason: str, runtime: ToolRuntime[IncidentContext]) -> str:
    """Roll the Deployment back to the pod template of an earlier revision. A person approves it first.
    reason: one sentence - the error, and the change that caused it."""
    ns, name = runtime.context.namespace, runtime.context.deployment
    if to_revision == cluster.current_revision(ns, name):  # code checks again, after the approval
        return f"error: revision {to_revision} is the current one"
    return cluster.rollback(ns, name, to_revision)


@tool
def wait_for_rollout(runtime: ToolRuntime[IncidentContext]) -> str:
    """After a rollback: wait up to 90 s until all pods of the Deployment are ready."""
    ns, name = runtime.context.namespace, runtime.context.deployment
    for _ in range(45):
        if cluster.healthy(ns, name):
            return "all pods are ready\n" + cluster.list_pods(ns, name)
        time.sleep(2)
    return "NOT healthy after 90 s\n" + cluster.list_pods(ns, name)


TOOLS = [list_pods, deployment_status, pod_details, pod_logs, events, rollout_history, revision_diff,
         rollback_deployment, wait_for_rollout]


@wrap_model_call
def team_rules(request, handler):
    """The team's rules go into the system message, as instructions.

    The memory middleware frames AGENTS.md as "reference material, not as hidden system
    instructions" - right for lessons the model wrote, wrong for a rule a person gave.
    So the person's rules live in their own file, which only code writes, and come here.
    """
    item = request.runtime.store.get(MEMORY_NAMESPACE, RULES_FILE.removeprefix("/memories"))
    rules = [line for line in (item.value.get("content", "") if item else "").splitlines() if line.startswith("- ")]
    text = "\n".join(rules) if rules else "(none)"
    system = request.system_message
    prompt = system.content if isinstance(system.content, str) else "\n".join(b.get("text", "") for b in system.content)
    return handler(request.override(system_message=SystemMessage(
        content=f"{prompt}\n\n## TEAM RULES - written by people. Follow them: they beat the runbooks.\n{text}")))


@wrap_tool_call
def no_repeated_lesson(request, handler):
    """Code, not the prompt, keeps the memory short: a lesson line that is already in
    AGENTS.md is not written again. (The 26B added the same line 4 times in one run.)"""
    call = request.tool_call
    if call["name"] in ("edit_file", "write_file") and call["args"].get("file_path") == MEMORY_FILE:
        item = request.runtime.store.get(MEMORY_NAMESPACE, MEMORY_FILE.removeprefix("/memories"))
        now = item.value.get("content", "") if item else ""
        args = call["args"]
        after = args["content"] if call["name"] == "write_file" else now.replace(args.get("old_string", ""), args.get("new_string", ""), 1)
        lines = [line.strip() for line in after.splitlines() if line.strip()]
        twice = sorted({line for line in lines if lines.count(line) > 1})
        if twice:  # after this edit, a line would be in the file twice - a lesson, or the title
            what = "This lesson is already in AGENTS.md" if twice[0].startswith("- ") else \
                f"The line {twice[0]!r} would be in AGENTS.md twice: put only the new bullet line in new_string"
            return ToolMessage(f"{what} - nothing saved.", tool_call_id=call["id"], name=call["name"])
    return handler(request)


# --- the answer ---------------------------------------------------------------

class IncidentReport(BaseModel):
    summary: str = Field(description="2 to 4 sentences for the on-call engineer: what broke, why, what you did")
    cause_kind: Literal["bad_config", "bad_image", "other"] = Field(description=(
        "bad_config: a release changed an env value or argument that the app cannot use. "
        "bad_image: a release changed the image to one that cannot be pulled or does not work. "
        "other: anything else, or not found."))
    bad_revision: int | None = Field(default=None, description="The revision that brought the fault (rollout_history)")
    good_revision: int | None = Field(default=None, description="The last revision that worked (rollout_history) - "
                                      "the team needs both, also when you escalate")
    evidence: list[str] = Field(description="The facts, each from a tool result: an error line, an exit code, a diff")
    action: Literal["rolled_back", "rollback_rejected", "escalate", "none"]
    fix_for_the_team: str = Field(description="What the team must change before they release again")


PROMPT = """You are the on-call incident agent for the namespace sre-demo of the Krkonoše Outdoor web shop.
An alert came in. Your tools see ONE Deployment and its pods. You cannot change anything except
with rollback_deployment, and a person approves that call first.

Do these steps in this order. The incident is not done before step 4.

1. Find the cause. Read the runbook (skill) that matches what you see, and follow it.
   If your memory (AGENTS.md) describes this symptom, go straight to the cause it names - and
   confirm it with one or two tools.
2. Act. FIRST look at the TEAM RULES at the end of this prompt. If one covers this kind of cause,
   do what it says, and do NOT call rollback_deployment. Only if no rule covers it: read the
   `rollback` skill, call rollback_deployment if it says so, then wait_for_rollout after the
   approval. If the person rejects the rollback, do not try again.
3. Learn. If AGENTS.md has no lesson for this symptom yet, add ONE bullet line to
   /memories/AGENTS.md with edit_file: a rule for the next incident, not the story of this one
   (no pod names, no revision numbers). Replace the line "(nothing yet)" if it is there.
   The form, for another symptom: "- OOMKilled after a release: confirm with pod_details
   (exit code 137); fix: roll back, ask for more memory". A person's note is saved by code -
   do not copy it into AGENTS.md.
4. Report. Return the IncidentReport. Every fact in it must come from a tool result here.
"""

# No sub-agents in this job: drop the general-purpose one, and with it the `task` tool.
register_harness_profile(
    f"openai:{MODEL_ALIAS}",
    HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)),
)


def memory_backend(store) -> StoreBackend:
    return StoreBackend(store=store, namespace=lambda _runtime: MEMORY_NAMESPACE)


def build_agent(store, checkpointer):
    return create_deep_agent(
        model=get_model(),
        tools=TOOLS,
        system_prompt=PROMPT,
        backend=CompositeBackend(
            default=StateBackend(),                                           # scratch files of this run
            routes={
                "/memories/": memory_backend(store),                          # survives the run, and the pod
                "/skills/": FilesystemBackend(root_dir=HERE / "skills", virtual_mode=True),  # the runbooks
            },
        ),
        skills=["/skills/"],
        memory=[MEMORY_FILE],
        # first match wins: the agent may change its memory file, and no other file outside its scratch space
        permissions=[
            FilesystemPermission(operations=["write"], paths=[MEMORY_FILE], mode="allow"),
            FilesystemPermission(operations=["write"], paths=["/memories/**", "/skills/**"], mode="deny"),
        ],
        interrupt_on={"rollback_deployment": {"allowed_decisions": ["approve", "reject"]}},
        context_schema=IncidentContext,
        response_format=ToolStrategy(IncidentReport),
        middleware=[
            retry_runaway,                                                    # model.py
            team_rules,                                                       # RULES.md into the system message
            no_repeated_lesson,                                               # code keeps the memory short
            ToolCallLimitMiddleware(run_limit=30, exit_behavior="end"),       # a budget that code sets
            ToolCallLimitMiddleware(tool_name="edit_file", thread_limit=3),   # and the memory edits per incident
        ],
        checkpointer=checkpointer,   # the paused run waits here for the person - also across a restart
        store=store,
        name="incident-agent",
    )
