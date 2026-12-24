"""The deep agent: a lead lawyer, a reviewer per contract, and a reviewer per
amendment that the first reviewers find.

    lead (create_deep_agent)
      write_todos   - the plan: one todo per contract of the index, and one more
                      for each amendment or side letter that a review names
      task × N      - contract-reviewer, ONE contract each, in its own context
      task × M      - amendment-reviewer, ONE amendment + its contract
      the memo      - response_format=Memo

The index of the data room is only where the plan STARTS. The seller filed an
amendment and a side letter next to their contracts and did not list them, and
one contract names an annex that is not in the data room at all. Only a
reviewer who reads a contract learns that. So the second round of work is not
known before the first round is back - a graph cannot draw it.

The lead never reads a file of the data room. `permissions` deny it the data
room (also `ls` and `glob`), so it knows only what the reviews tell it.

The files:
    /dataroom/...   FilesystemBackend - the contracts on disk, read-only for everyone
    everything else StateBackend      - the agents' own notes, in the run's state
"""

from pathlib import Path
from typing import Literal

from deepagents import (
    FilesystemPermission,
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from langchain.agents.middleware import TodoListMiddleware
from langchain.agents.structured_output import ToolStrategy
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pydantic import BaseModel, Field

from model import MODEL_ALIAS, get_model, retry_runaway

# --- what the agents return ------------------------------------------------


class Flag(BaseModel):
    kind: Literal[
        "change_of_control",
        "change_of_control_payment",
        "assignment",
        "exclusivity",
        "non_compete",
        "termination_for_convenience",
        "uncapped_liability",
        "minimum_commitment",
        "auto_renewal",
        "other",
    ] = Field(description=(
        "change_of_control: the deal itself lets the other side terminate, or ends a licence. "
        "change_of_control_payment: the deal itself triggers a bonus, a payment or the vesting of options. "
        "assignment: the contract cannot be transferred without consent. "
        "exclusivity: the target must buy only from, or sell only through, one party. "
        "non_compete: the target or its affiliates may not compete somewhere. "
        "termination_for_convenience: the other side may end the contract without a reason. "
        "uncapped_liability: a liability with no limit. "
        "minimum_commitment: a minimum spend or a payment for leaving early. "
        "auto_renewal: the contract renews unless someone gives notice. "
        "other: any other risk for a buyer."
    ))
    quote: str = Field(description="The exact words of the clause, copied from the contract. One or two sentences. No clause number.")
    risk: Literal["high", "medium", "low"] = Field(description=(
        "high: can block the deal or lose a key customer, licence or market. "
        "medium: costs money or needs a decision before closing. "
        "low: worth knowing, normal in this kind of contract."
    ))
    why: str = Field(description="One sentence: what this means for the buyer in THIS deal.")


class Related(BaseModel):
    name: str = Field(description="The document as the contract names it, for example 'Amendment No. 1' or 'Annex E'")
    path: str = Field(default="", description=(
        "Its file in the data room, for example /dataroom/CUS-01-A1_bohemia_retail_amendment.txt. "
        "Empty if `ls /dataroom/` shows no file for it."))
    why: str = Field(description="One sentence: what it changes in the contract, or which word of a flag it defines")


class ContractReview(BaseModel):
    file: str = Field(description="The path of the contract you reviewed, for example /dataroom/CUS-01_bohemia_retail_msa.txt")
    counterparty: str = Field(description="The other party of the target in this contract")
    annual_value_eur: float | None = Field(default=None, description="The yearly value in EUR, if the contract says it")
    flags: list[Flag] = Field(default_factory=list, description="Every red flag. An empty list if the contract is clean.")
    related: list[Related] = Field(default_factory=list, description=(
        "Other documents that change this contract or add to it (an amendment, a side letter), and an annex "
        "that defines a word used in one of your flags. Not the schedules or annexes with prices, service "
        "levels, stores, customers or processes. An empty list if there are none."))
    summary: str = Field(description="Two sentences: what the contract is, and what matters most for the buyer")


class AmendmentReview(BaseModel):
    file: str = Field(description="The path of the amendment or side letter you reviewed")
    base: str = Field(description="The path of the contract that it changes, for example /dataroom/CUS-01_bohemia_retail_msa.txt")
    removes: list[str] = Field(default_factory=list, description=(
        "The clause numbers of the CONTRACT that this document deletes, or replaces so that their red flag "
        "is gone, for example [\"14.2\"]. Only clauses that this document names. An empty list if none."))
    flags: list[Flag] = Field(default_factory=list, description=(
        "NEW red flags in THIS document. Quote this document, not the contract. An empty list if none."))
    summary: str = Field(description="Two sentences: what this document changes, and what it means for the buyer")


class Memo(BaseModel):
    summary: str = Field(description="4 to 6 sentences for the deal team: the big picture of the data room")
    blockers: list[str] = Field(default_factory=list, description="What must be solved before signing. One line each, with the contract number")
    next_steps: list[str] = Field(default_factory=list, description="Concrete actions for the deal team. One line each")


# --- the agents -------------------------------------------------------------

REVIEWER_PROMPT = """You are a lawyer in an M&A due diligence team. You review ONE contract of the target company.

1. Read /dataroom/DEAL.md - who buys whom.
2. Read the one contract named in your task with read_file. Read the whole file.
3. Find the red flags in the contract AS IT IS WRITTEN. For each red flag, copy the exact words from
   the contract into `quote`. Never write a quote that is not in the contract.
4. Does the contract name an amendment or a side letter, or an annex that defines a word used in one of
   your flags? Then run `ls /dataroom/` once. A related file starts with the number of this contract,
   for example CUS-01-A1_... for CUS-01. List each such document in `related`, with its path, or with
   an empty path if there is no file for it. Do not read it: another lawyer reviews it.
5. Return a ContractReview. If the contract is clean, return no flags.

Think about the buyer in DEAL.md: a clause about "Affiliates" can bind the buyer's other companies after closing."""

AMENDMENT_PROMPT = """You are a lawyer in an M&A due diligence team. You review ONE amendment or side letter
of the target company, together with the contract it changes.

1. Read /dataroom/DEAL.md - who buys whom.
2. Read both files named in your task with read_file: the amendment or side letter, and the contract.
3. Return an AmendmentReview:
   - removes: the clause numbers of the CONTRACT that the document deletes, or replaces so that their
     red flag is gone. Only clauses that the document names.
   - flags: NEW red flags in the amendment or side letter itself. Copy the exact words from IT into
     `quote`, never from the contract. Never write a quote that is not in the document."""

LEAD_PROMPT = """You lead an M&A due diligence review. You cannot read the data room yourself. Two
sub-agents read it for you:
- contract-reviewer: ONE contract per task.
- amendment-reviewer: ONE amendment or side letter per task, together with the contract it changes.

1. Call write_todos with one todo per contract of the index.
2. For each contract, call the task tool with subagent_type "contract-reviewer" and a description that
   is only the path, for example "Review /dataroom/CUS-01_bohemia_retail_msa.txt".
3. A review can list `related` documents. For each one WITH a path: add a todo for it with write_todos,
   then call the task tool with subagent_type "amendment-reviewer" and the description
   "Review /dataroom/<the related file> - it changes /dataroom/<the contract>".
   A related document with an EMPTY path is not in the data room. Code puts it on the request list
   for the seller - do not look for it.
4. Mark a todo completed when its review is back. When every todo is completed, return the Memo.
   Base it only on the reviews: an amendment can remove a red flag of its contract, and a side letter
   can add one."""

# deepagents adds 2 things that this job does not need: `execute` (there is
# no sandbox here) and a general-purpose sub-agent next to ours. Fewer tools,
# fewer ways for a small model to go wrong. Profiles are keyed by provider:model.
register_harness_profile(
    f"openai:{MODEL_ALIAS}",
    HarnessProfile(
        excluded_tools=frozenset({"execute"}),
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
    ),
)


# a sub-agent may read the data room, and write nothing. Its own rules REPLACE the lead's.
READ_ONLY = [FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")]


def build_agent(dataroom_dir: Path):
    reviewer = {
        "name": "contract-reviewer",
        "description": "Reviews ONE contract of the data room for M&A red flags. The task description is the path of the contract.",
        "system_prompt": REVIEWER_PROMPT,
        "tools": [],                       # only the built-in file tools
        "middleware": [retry_runaway],     # model.py: a reply that looped gets one more try
        "response_format": ToolStrategy(ContractReview),  # its JSON is the task tool's result
        "permissions": READ_ONLY,
    }
    amendment_reviewer = {
        "name": "amendment-reviewer",
        "description": ("Reviews ONE amendment or side letter together with the contract it changes. The task "
                        "description names both paths."),
        "system_prompt": AMENDMENT_PROMPT,
        "tools": [],
        "middleware": [retry_runaway],
        "response_format": ToolStrategy(AmendmentReview),
        "permissions": READ_ONLY,
    }
    return create_deep_agent(
        model=get_model(),
        system_prompt=LEAD_PROMPT,
        subagents=[reviewer, amendment_reviewer],
        backend=CompositeBackend(
            default=StateBackend(),
            routes={"/dataroom/": FilesystemBackend(root_dir=dataroom_dir, virtual_mode=True)},
        ),
        # first match wins: the lead may neither read nor change a file of the data room. `ls` and
        # `glob` leave those files out, so the lead cannot find the amendments by itself.
        permissions=[FilesystemPermission(operations=["read", "write"], paths=["/dataroom/**"], mode="deny")],
        response_format=ToolStrategy(Memo),
        # deepagents 0.7 adds write_todos only with this middleware. Here the plan GROWS: the index
        # gives the first todos, and each amendment that a review names adds one more.
        middleware=[TodoListMiddleware(), retry_runaway],
        # within one run: main.py sends the lead back if a contract has no review.
        # A checkpoint can carry code, so it may load only the classes named here.
        checkpointer=InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=[("review", "Memo")])),
        name="due-diligence-lead",
    )
