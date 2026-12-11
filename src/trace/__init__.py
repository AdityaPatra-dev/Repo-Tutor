# src/trace/__init__.py
"""Execution Trace Engine for Repo-Tutor.

Provides Pydantic models for tracing Python function execution,
a sandboxed tracer using sys.settrace, and utilities for
redacting sensitive information from trace data.
"""

from __future__ import annotations

from .models import TraceEvent, StateSnapshot, ExecutionTrace
from .redactor import redact_value
from .python_tracer import trace_callable

__all__ = [
    "TraceEvent",
    "StateSnapshot",
    "ExecutionTrace",
    "redact_value",
    "trace_callable",
]
