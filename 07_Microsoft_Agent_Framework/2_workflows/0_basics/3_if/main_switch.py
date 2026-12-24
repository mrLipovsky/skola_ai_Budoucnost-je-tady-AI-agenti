import asyncio
from typing import List
from datetime import datetime
from typing_extensions import Never
from agent_framework import (
    WorkflowBuilder,
    WorkflowContext,
    executor,
    Case,
    Default
)


# Node 1
@executor(id="a")
async def node_a(message: str, ctx: WorkflowContext[str]) -> None:
    # shared state
    ctx.set_state("node_a", f"A - {datetime.now().strftime("%S.%f")}")

     # Yield output - this will be captured in the result
    await ctx.yield_output(f"Node A completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(message)



# Node 2
@executor(id="b")
async def node_b(message: str, ctx: WorkflowContext[str]) -> None:
    # shared state
    ctx.set_state("node_b", f"B - {datetime.now().strftime("%S.%f")}")

     # Yield multiple outputs from same node
    await ctx.yield_output(f"Node B started processing")
    await ctx.yield_output(f"Node B completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"From B: {message}")


# Node 3
@executor(id="c")
async def node_c(message: str, ctx: WorkflowContext[str]) -> None:
    # shared state
    ctx.set_state("node_c", f"C - {datetime.now().strftime("%S.%f")}")

    await ctx.yield_output(f"Node C completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"From C: {message}")


# Node 4
@executor(id="d")
async def node_d(message: str, ctx: WorkflowContext[Never, str]) -> None:
    # shared state
    ctx.set_state("node_d", f"D - {datetime.now().strftime("%S.%f")}")

    await ctx.yield_output(f"Node D completed at {datetime.now()}")

    # Yield final output
    await ctx.yield_output(f"✅ Workflow completed successfully!")
    await ctx.yield_output(f"Final message was: {message}")



def route_to_b(message: str) -> bool:
    if message.startswith("What is") == True:
        print("Routing to Node B")
        return True

def route_to_c(message: str) -> bool:
    if message.startswith("What is") == False:
        print("Routing to Node C")
        return True


# Build the workflow
workflow = (
    WorkflowBuilder(start_executor=node_a)
    .add_switch_case_edge_group(
            node_a,
            [
                Case(condition=route_to_b, target=node_b),
                Case(condition=route_to_c, target=node_c),
                Default(target=node_d),
            ],
        )
    .build()
)


async def main():

    print("Starting workflow...\n")

    result = await workflow.run("What is the meaning of life?")

    print("\n=== WORKFLOW EVENTS ===")
    for event in result:
        print(event)

    print("\n=== WORKFLOW OUTPUTS ===")
    outputs = result.get_outputs()
    for output in outputs:
        print(output)

    # GET SHARED STATE - Option 1: Access entire state
    shared_state_dict = workflow._runner.state.export_state()
    print("\n=== ALL SHARED STATE ===")
    for key, value in shared_state_dict.items():
        if not key.startswith('_'):  # Skip internal keys
            print(f"{key}: {value}")

    # GET SHARED STATE - Option 2: Access individual keys
    print("\n=== INDIVIDUAL VALUES ===")
    for node_name in ["node_a", "node_b", "node_c", "node_d"]:
        value = workflow._runner.state.get(node_name)
        if value is not None:
            print(f"{node_name}: {value}")
        else:
            print(f"{node_name}: NOT FOUND")

    # GET SHARED STATE - Option 3: Check if key exists
    print("\n=== CHECK KEY EXISTENCE ===")
    has_node_a = workflow._runner.state.has("node_a")
    print(f"Has 'node_a': {has_node_a}")

    has_nonexistent = workflow._runner.state.has("nonexistent")
    print(f"Has 'nonexistent': {has_nonexistent}")



if __name__ == "__main__":

    # Run standard execution
    asyncio.run(main())
