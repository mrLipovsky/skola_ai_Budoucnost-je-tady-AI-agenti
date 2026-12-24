import asyncio
from typing import List
from datetime import datetime
from typing_extensions import Never
from agent_framework import (
    WorkflowBuilder,
    WorkflowContext,
    executor,
    WorkflowViz
)


# Node 1
@executor(id="a")
async def node_a(message: str, ctx: WorkflowContext[str]) -> None:
    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node A started processing...")

    # shared state
    ctx.set_state("node_a", f"A - {datetime.now().strftime("%S.%f")}")

    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node A completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done From A")



# Node 2
@executor(id="b")
async def node_b(message: str, ctx: WorkflowContext[str]) -> None:
    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node B started processing...")

    # shared state
    ctx.set_state("node_b", f"B - {datetime.now().strftime("%S.%f")}")

     # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node B completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done From B")


# Node 3
@executor(id="c")
async def node_c(message: str, ctx: WorkflowContext[str]) -> None:
    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node C started processing...")

    # shared state
    ctx.set_state("node_c", f"C - {datetime.now().strftime("%S.%f")}")

    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node C completed at {datetime.now()}")

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done From C")


# Node 4
@executor(id="d")
async def node_d(message: str, ctx: WorkflowContext[Never, str]) -> None:
    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node D started processing...")

    # shared state
    ctx.set_state("node_d", f"D - {datetime.now().strftime("%S.%f")}")

    # Yield output - stream progress of workflow to "outside" world
    await ctx.yield_output(f"Node D completed at {datetime.now()}")

    # No need to send message, this is the last node\
    # DONE

# Build the workflow
workflow = (
    WorkflowBuilder(start_executor=node_a)
    .add_edge(node_a, node_b)
    .add_edge(node_b, node_c)
    .add_edge(node_c, node_d)
    .build()
)


async def main():


    print("Starting workflow...\n")

    result = await workflow.run("Message 1")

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


async def main_streaming():
      print("Starting workflow with streaming...\n")

      print("="*60)
      print("REAL-TIME OUTPUTS")
      print("="*60)

      async for event in workflow.run("Message 1", stream=True):
          # Process output events as it happens
          if event.type == "output":
              print(f"OUTPUT from {event.executor_id}: {event.data}")
          elif event.type == "executor_invoked":
              print(f"Executor '{event.executor_id}' started")
          elif event.type == "executor_completed":
              print(f"Executor '{event.executor_id}' completed")
          else:
              # Other events (WorkflowStartedEvent, WorkflowStatusEvent, etc.)
              print(f"{event.type}")

      print("\nWorkflow completed!")

if __name__ == "__main__":

    # Run standard execution
    asyncio.run(main())

    # Run streaming execution
    # asyncio.run(main_streaming())
