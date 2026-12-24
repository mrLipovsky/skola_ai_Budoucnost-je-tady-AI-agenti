"""1.5 Prompts — low-level.

Argument metadata is declared by hand; there is no signature introspection.
"""

import asyncio

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

PROMPTS = [
    types.Prompt(
        name="review_book",
        description="Draft a book review.",
        arguments=[
            types.PromptArgument(name="title", description="Book title", required=True),
            types.PromptArgument(name="tone", description="Review tone", required=False),
        ],
    ),
    types.Prompt(
        name="compare_books",
        description="Compare two books.",
        arguments=[
            types.PromptArgument(name="first", required=True),
            types.PromptArgument(name="second", required=True),
        ],
    ),
]


async def on_list_prompts(ctx, params) -> types.ListPromptsResult:
    return types.ListPromptsResult(prompts=PROMPTS)


async def on_get_prompt(ctx, params) -> types.GetPromptResult:
    args = params.arguments or {}

    if params.name == "review_book":
        tone = args.get("tone", "neutral")
        text = f"Write a {tone} review of the book '{args['title']}'. Three paragraphs."
    elif params.name == "compare_books":
        text = (
            f"Compare '{args['first']}' and '{args['second']}'. "
            "Cover themes, style and impact."
        )
    else:
        raise ValueError(f"unknown prompt: {params.name}")

    return types.GetPromptResult(
        messages=[
            types.PromptMessage(
                role="user", content=types.TextContent(type="text", text=text)
            )
        ]
    )


server = Server(
    "prompts-lowlevel",
    on_list_prompts=on_list_prompts,
    on_get_prompt=on_get_prompt,
)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
