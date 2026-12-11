# src/trace/models.py
"""Pydantic models for trace data.

Defines structures for tracing Python execution events, state snapshots,
and complete execution traces with provenance tracking.
"""

from __future__ import annotations

from typing import List, Optional, Dict, Literal
from pydantic import BaseModel, Field, validator

class TraceEvent(BaseModel):
    """Represents a single tracing event.

    Captures call, return, and exception events with file context,
    local variables (redacted), and return values.
    """
    seq: int = Field(..., description="Sequential event number")
    event_type: Literal["call", "return", "exception"] = Field(
        ..., description="Type of tracing event"
    )
    file_path: str = Field(..., description="Absolute path of the source file")
    func_name: str = Field(..., description="Name of the traced function")
    line_no: int = Field(..., description="Line number in the source file")
    locals_diff: Dict[str, str] = Field(
        default_factory=dict, description="Local variables captured and redacted"
    )
    return_repr: Optional[str] = Field(
        None, description="String representation of return value or exception"
    )

    @validator("locals_diff", pre=True)
    def validate_locals_diff(cls, v):
        # Ensure all values are strings after redaction
        return {str(k): str(v) for k, v in v.items()}

class StateSnapshot(BaseModel):
    """Represents a snapshot of local variables at a specific execution point.

    Useful for capturing intermediate states during complex computations.
    """
    variables: Dict[str, str] = Field(
        default_factory=dict, description="Snapshot of local variables as strings"
    )
    timestamp: float = Field(..., description="Timestamp when snapshot was taken")
    file_path: str = Field(..., description="File path at snapshot time")
    func_name: str = Field(..., description="Function name containing the snapshot")
    line_no: int = Field(..., description="Line number of the snapshot")
    provenance: Literal[
        "observed", "test_derived", "static_inference", "illustrative"
    ] = Field(..., description="How the snapshot was obtained")

class ExecutionTrace(BaseModel):
    """Complete trace of a function execution.

    Contains all events, metadata about the repository state, and provenance
    information for reproducibility and auditability.
    """
    provenance: Literal[
        "observed", "test_derived", "static_inference", "illustrative"
    ] = Field(..., description="How the trace was generated")
    repo_commit_or_hash: str = Field(..., description="Git commit SHA for reproducibility")
    events: List[TraceEvent] = Field(
        default_factory=list, description="List of tracing events in order"
    )
    snapshots: Optional[List[StateSnapshot]] = Field(
        None, description="Optional state snapshots (currently unused in v1)"
    )

    @validator("provenance")
    def validate_provenance(cls, v):
        allowed = ["observed", "test_derived", "static_inference", "illustrative"]
        if v not in allowed:
            raise ValueError(f"provenance must be one of {allowed}")
        return v
