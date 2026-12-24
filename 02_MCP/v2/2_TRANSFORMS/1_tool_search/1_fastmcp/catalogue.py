"""A deliberately oversized tool catalogue: 60 tools across 6 domains.

Shared by server_plain.py and server.py so the only difference between them
is the transform.
"""

from fastmcp import FastMCP

DOMAINS = {
    "database": ["query", "insert", "update", "delete", "migrate", "backup", "restore", "vacuum", "index", "explain"],
    "email": ["send", "draft", "search", "archive", "label", "forward", "reply", "schedule", "unsubscribe", "spam"],
    "calendar": ["create_event", "move_event", "cancel_event", "find_slot", "invite", "rsvp", "remind", "recur", "share", "busy"],
    "files": ["read", "write", "move", "copy", "delete", "search", "compress", "extract", "checksum", "watch"],
    "billing": ["create_invoice", "void_invoice", "refund", "charge", "subscribe", "cancel_sub", "list_plans", "apply_coupon", "tax_report", "dunning"],
    "monitoring": ["fire_alert", "ack_alert", "silence", "list_incidents", "escalate", "postmortem", "slo_status", "trace", "log_query", "heartbeat"],
}


def build(name: str, **kwargs) -> FastMCP:
    mcp = FastMCP(name, **kwargs)
    for domain, verbs in DOMAINS.items():
        for verb in verbs:
            tool_name = f"{domain}_{verb}"

            def make(tn: str, d: str, v: str):
                def fn(target: str = "") -> str:
                    return f"{tn} ran on {target!r}"

                fn.__name__ = tn
                fn.__doc__ = f"{v.replace('_', ' ').capitalize()} in the {d} system."
                return fn

            mcp.tool(make(tool_name, domain, verb))
    return mcp
