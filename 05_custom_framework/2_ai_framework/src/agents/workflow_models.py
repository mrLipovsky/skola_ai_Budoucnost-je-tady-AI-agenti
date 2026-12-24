"""Pydantic models for structured outputs in workflow execution"""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class WorkflowTaskOutput(BaseModel):
    """Output model for task nodes in workflow"""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "result": "Successfully analyzed the data and found 3 key insights",
                    "variables": {
                        "insights_count": 3,
                        "analysis_summary": "Data shows positive trend...",
                        "key_metrics": {"growth": 0.15, "retention": 0.85},
                    },
                }
            ]
        }
    )

    result: str = Field(description="The main result or output of the task execution")
    variables: Dict[str, Any] = Field(
        default_factory=dict,
        description="Variables to store in workflow state for use by subsequent nodes",
    )


class WorkflowConditionOutput(BaseModel):
    """Output model for condition nodes in workflow"""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "condition_met": True,
                    "reasoning": "The search results contain relevant information about AI trends",
                    "variables": {"has_relevant_results": True, "result_quality": "high"},
                }
            ]
        }
    )

    condition_met: bool = Field(
        description="Whether the condition was met (true) or not (false)"
    )
    reasoning: str = Field(description="Explanation of why the condition was or wasn't met")
    variables: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional variables to store based on condition evaluation",
    )


class WorkflowNodeSpec(BaseModel):
    """One node of a workflow the LLM designs (dynamic workflow generation)."""

    id: str = Field(description="Unique identifier. The first node is 'start', the last is 'end'")
    type: Literal["start", "task", "condition", "parallel", "end"]
    name: str = Field(description="Short descriptive name")
    description: str = Field(default="", description="What this node does")
    next: List[str] = Field(
        default_factory=list,
        description="Next node ids. For a condition: [id if true, id if false]",
    )
    data: Dict[str, Any] = Field(default_factory=dict, description="Extra data, e.g. output_var")
    condition: Optional[str] = Field(default=None, description="Only for condition nodes")


class WorkflowDefinition(BaseModel):
    """A whole workflow, in the shape WorkflowAgent.build_workflow() reads."""

    nodes: List[WorkflowNodeSpec]
