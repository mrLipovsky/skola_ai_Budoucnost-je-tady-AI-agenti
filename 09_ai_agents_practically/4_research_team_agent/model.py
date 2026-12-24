"""How every lesson in this chapter reaches a model.

Nothing here names a provider, a base URL of an inference server, or a model
file. It names an ALIAS on the gateway in ../0_infra, and the gateway decides
what actually serves it - LM Studio on this machine by default, the same model
on OpenRouter when that is not available.

That indirection is the point, and it is worth being explicit about why a
tutorial bothers: the alternative is `ChatOpenAI(model="google/gemma-4-e4b",
base_url="http://localhost:1234/v1", ...)` copy-pasted into every file, and
then "try it against a different model" means editing all of them and
"production uses a different key" is a merge conflict.
"""

import json
import os
import re

from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers.openai_tools import PydanticToolsParser
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import ValidationError

load_dotenv()


class StructuredOutputError(RuntimeError):
    """The model did not return a usable object for the requested schema."""


def _json_from_text(text: str) -> dict | None:
    """Find a JSON object in a model's prose reply.

    Tries a fenced ```json block first, then falls back to the outermost
    braces. Returns None if there is nothing parseable.
    """
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    candidates = [fenced.group(1)] if fenced else []

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])

    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return None

# Defaults match ../0_infra/docker-compose.yml, so this works with no .env.
GATEWAY_URL = os.getenv("LLM_GATEWAY_URL", "http://localhost:4100/v1")
GATEWAY_KEY = os.getenv("LLM_GATEWAY_KEY", "sk-agents-practically")


def get_model(alias: str = "agent", **kwargs) -> ChatOpenAI:
    """A chat model, by JOB.

    `alias` is one of the names defined in ../0_infra/litellm_config.yaml:

        agent   tool-calling agent loops   (local, falls back to OpenRouter)
        chat    plain LLM calls            (local, falls back to OpenRouter)
        judge   LLM-as-judge / evaluation  (OpenRouter - see lesson 5)

    temperature=0 by default: every lesson here does extraction, routing or
    tool selection, where the same input giving a different answer on Tuesday
    is a bug and not creativity.
    """
    return ChatOpenAI(
        model=alias,
        base_url=GATEWAY_URL,
        api_key=GATEWAY_KEY,
        temperature=kwargs.pop("temperature", 0),
        # >> WITHOUT THIS, STREAMING RESPONSES CARRY NO TOKEN COUNTS AT ALL.
        # >> An OpenAI-compatible server only emits a usage block on a streamed
        # >> response if the request asked for one (`stream_options:
        # >> {include_usage: true}`), and this is the flag that asks. Lesson 5's
        # >> per-thread usage tracker reported `input_tokens: 0` for every
        # >> streamed turn until it was set - the middleware was firing
        # >> correctly and there was simply nothing on the message to read.
        stream_usage=True,
        **kwargs,
    )


def structured(model: BaseChatModel, schema: type) -> Runnable:
    """Get a Pydantic object back from the model. Use this, not
    `.with_structured_output(schema)`, everywhere in this chapter.

    >> TWO SEPARATE PROBLEMS MADE THE OBVIOUS CALL UNUSABLE HERE, and both are
    >> the kind of thing you only find by running it.
    >>
    >> 1. `with_structured_output(schema)` defaults to method="json_schema",
    >>    which asks for grammar-constrained decoding. On this model's local Q4
    >>    build that is broken for FREE-TEXT fields: enum fields come out
    >>    correct and then generation collapses mid-string into a repetition
    >>    loop -
    >>
    >>      {"category": "order_status", "urgency": "low", "summary": "The user
    >>       is requesting a process to start a classificationergle_ ownings of
    >>       classification lund-1042 ... 로나로나로나로나로나로나로나로나...
    >>
    >>    - until max_tokens, surfacing as LengthFinishReasonError. A schema of
    >>    enums ONLY finishes cleanly, so the trigger is the free string.
    >>
    >> 2. `with_structured_output(schema, method="function_calling")` fixes
    >>    that by going down the tool-calling path instead - but it forces the
    >>    tool with an OBJECT tool_choice, `{"type":"function","function":
    >>    {"name":"Triage"}}`, and LM Studio rejects that outright:
    >>
    >>      400 Invalid tool_choice type: 'object'.
    >>      Supported string values: none, auto, required
    >>
    >> So: bind the schema as the ONLY tool and force it with the STRING
    >> "required", which LM Studio does support. With one tool bound, "required"
    >> and "call this specific tool" mean the same thing.
    >>
    >> The result is not a downgrade. Tool calling is the channel every agent
    >> loop in this chapter already relies on, and on the triage message in
    >> lesson 1 it was also more ACCURATE than constrained JSON - json_schema
    >> said `order_status/low`, this says `returns_refunds/normal`, and the
    >> second is right.
    >>
    >> General rule worth keeping: on small local models, prefer tool calling
    >> over constrained JSON decoding for structured output.

    >> AND THEN IT ACCEPTS JSON IN THE MESSAGE BODY TOO, because "required"
    >> turns out not to be required.
    >>
    >> `tool_choice="required"` is a request, and LM Studio does not always
    >> honour it. Extracting the nested Invoice schema in lesson 3, the model
    >> ignored the bound tool entirely on all 8 documents and replied with a
    >> ```json fence in message content - `finish_reason="stop"`, no tool call,
    >> no error, and PERFECTLY CORRECT JSON sitting there unparsed. The task
    >> looked like "produce JSON", so it produced JSON.
    >>
    >> Rejecting that would mean failing on output that is completely usable,
    >> so the fallback reads the content, finds the object, and validates it
    >> against the same Pydantic model. Validation is what makes this safe
    >> rather than sloppy: whichever channel the data arrives through, it is
    >> the schema that decides whether it is acceptable.
    >>
    >> Worth generalising: with a local model, be strict about the SHAPE you
    >> accept and liberal about the CHANNEL it arrives on.

    It raises StructuredOutputError rather than returning None. The plain pipe
    `bind_tools(...) | PydanticToolsParser(first_tool_only=True)` yields None
    when the model produced no tool call, and None then travels to wherever it
    is used and dies there as `'NoneType' object has no attribute 'sql'` -
    several frames from the actual problem.

    The usual cause is not a refusal, it is `finish_reason == "length"`: the
    model spent its whole token budget on reasoning plus a long argument
    (lesson 2 hits this drafting multi-CTE SQL) and got cut off mid-call. That
    is why the message below names the finish reason - it is the difference
    between "raise max_tokens" and "fix your schema", and you cannot tell
    which from a NoneType error.
    """
    bound = model.bind_tools([schema], tool_choice="required")
    parser = PydanticToolsParser(tools=[schema], first_tool_only=True)

    def _invoke(messages):
        message = bound.invoke(messages)

        # Channel 1: a real tool call. What we asked for.
        parsed = parser.invoke(message)
        if parsed is not None:
            return parsed

        # Channel 2: JSON in the message body. What we sometimes get anyway.
        payload = _json_from_text(str(message.content or ""))
        if payload is not None:
            try:
                return schema.model_validate(payload)
            except ValidationError as exc:
                raise StructuredOutputError(
                    f"The model returned JSON that is not a valid "
                    f"{schema.__name__}: {exc}"
                ) from exc

        finish = message.response_metadata.get("finish_reason")
        hint = (
            " The model ran out of output tokens mid-call - pass a larger"
            " max_tokens to get_model()."
            if finish == "length"
            else ""
        )
        raise StructuredOutputError(
            f"No {schema.__name__} was returned (finish_reason={finish!r}).{hint}"
        )

    return RunnableLambda(_invoke)


def get_embeddings() -> OpenAIEmbeddings:
    """The embedding model behind the `embed` alias (nomic-embed, 768 dims).

    check_embedding_ctx_length=False sends raw strings instead of tiktoken
    token ids. Without it LangChain tokenises with an OpenAI tokenizer that
    this model does not use, and the server receives token ids it will happily
    embed as if they were text - no error, just quietly worse retrieval.
    """
    return OpenAIEmbeddings(
        model="embed",
        base_url=GATEWAY_URL,
        api_key=GATEWAY_KEY,
        check_embedding_ctx_length=False,
    )
