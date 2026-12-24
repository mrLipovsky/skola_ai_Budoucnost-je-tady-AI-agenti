"""6.3 MRTR — Multi Round-Trip Requests.  ⭐ the heart of the new spec

Replaces server-initiated requests (sampling/createMessage, elicitation/create,
roots/list). A stateless server cannot push a request to a live client, so
instead it RETURNS one and the client RETRIES with the answer.

    round 1:  tools/call            -> resultType: "input_required"
                                       inputRequests: {...}, requestState: ...
    round 2:  tools/call + inputResponses -> resultType: "complete"

⚠️ NOTE: `ctx.elicit()` still exists but uses the OLD back-channel and fails on
a stateless transport with:
    "Cannot send 'elicitation/create': this transport context has no
     back-channel for server-initiated requests."
Returning InputRequiredResult is the 2026-07-28 way.
"""

import mcp_types as types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context

server = MCPServer("mrtr-demo")

LOAN_SCHEMA = {
    "type": "object",
    "properties": {"days": {"type": "integer", "description": "How many days"}},
    "required": ["days"],
}


@server.tool()
async def borrow_book(title: str, ctx: Context):
    """Borrow a book. Asks the user how many days, using MRTR."""
    answers = ctx.input_responses

    if answers is None or "loan" not in answers:
        # ---- ROUND 1: we need input. Return, do not push. ----
        return types.InputRequiredResult(
            input_requests={
                "loan": types.ElicitRequest(
                    params={
                        "message": f"How many days do you want '{title}'?",
                        "requestedSchema": LOAN_SCHEMA,
                    }
                )
            },
            # requestState is echoed back on the retry -> correlate without a session.
            request_state=title,
        )

    # ---- ROUND 2: the client retried, carrying the answer ----
    reply = answers["loan"]
    if reply.action != "accept":
        return f"cancelled ({reply.action})"

    days = reply.content["days"]
    borrowed = ctx.request_state or title
    return f"'{borrowed}' borrowed for {days} days"


if __name__ == "__main__":
    server.run(transport="stdio")
