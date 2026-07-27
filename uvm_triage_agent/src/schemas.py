"""
Pydantic schemas for the UVM Debug Triage Agent.

These define the structured data shapes used throughout the pipeline:
- FailureRecord: one parsed failure line from the UVM log
- RootCauseCluster: a group of failures the agent believes share one root cause
- TriageReport: the final structured output of the full agent run
"""

from pydantic import BaseModel, Field
from typing import Optional


class FailureRecord(BaseModel):
    """A single parsed failure extracted from the raw UVM log."""

    id: str = Field(..., description="Unique identifier for this failure, e.g. 'F1', 'F2'")
    timestamp: int = Field(..., description="Simulation time the failure occurred, in ns")
    severity: str = Field(..., description="e.g. 'UVM_ERROR' or 'UVM_FATAL'")
    component_path: str = Field(
        ..., description="Full hierarchical path, e.g. 'tb.dut.u_fifo.u_ctrl'"
    )
    message: str = Field(..., description="The raw failure/assertion message text")


class RootCauseCluster(BaseModel):
    """One root-cause hypothesis grouping one or more related failures."""

    primary_failure_id: str = Field(
        ..., description="ID of the earliest/most upstream failure in this cluster"
    )
    related_failure_ids: list[str] = Field(
        default_factory=list,
        description="IDs of other failures believed to be downstream symptoms of the same root cause",
    )
    likely_root_cause: str = Field(
        ..., description="Plain-language hypothesis of what actually went wrong"
    )
    suggested_fix_location: str = Field(
        ..., description="Module/signal where the fix should likely be applied"
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Agent's confidence in this hypothesis, 0-1"
    )
    reasoning: str = Field(
        ..., description="Short explanation of why the agent grouped/concluded this"
    )
    supporting_spec_context: Optional[str] = Field(
        default=None,
        description="Relevant spec/module description chunk retrieved via RAG that supports this hypothesis",
    )


class TriageReport(BaseModel):
    """The full structured output of one agent run over a UVM log."""

    total_failures_parsed: int
    clusters: list[RootCauseCluster] = Field(
        ..., description="All root-cause clusters identified by the agent"
    )
    unclustered_failure_ids: list[str] = Field(
        default_factory=list,
        description="Failures the agent could not confidently group into any cluster",
    )
