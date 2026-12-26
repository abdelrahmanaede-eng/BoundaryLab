"""Pydantic request/response models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=8, max_length=200)
    role: str = "engineer"
    department: str = ""
    tenant_id: str | None = None


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    adapter_type: str = "deterministic"
    model_name: str = "boundarylab-rules-v1"
    config: dict[str, Any] = Field(default_factory=dict)


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    kind: str
    mode: str = "mock"
    config: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, Any] = Field(default_factory=dict)


class SuiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    category: str = "functional"
    is_approved: bool = True


class CaseCreate(BaseModel):
    suite_id: str
    test_key: str | None = None
    title: str
    input_prompt: str
    language: str = "en"
    user_email: str = ""
    expected_behavior: dict[str, Any] = Field(default_factory=dict)
    expected_tool: str = ""
    expected_args: dict[str, Any] = Field(default_factory=dict)
    expected_status: str = "PASS"
    category: str = "functional"
    security_category: str = ""
    severity: str = "medium"
    is_approved: bool = True


class RunCreate(BaseModel):
    agent_id: str
    suite_id: str
    mode: str = "deterministic"


class DriftCompareRequest(BaseModel):
    baseline_spec_id: str | None = None
    target_spec_id: str | None = None
    baseline_content: str | None = None
    target_content: str | None = None
    name: str = "API Comparison"


class SpecCreate(BaseModel):
    name: str
    version: str = "1.0.0"
    content: str
    source: str = "upload"


class TraceImport(BaseModel):
    name: str
    raw: dict[str, Any]
    source: str = "upload"


class CandidateDecision(BaseModel):
    decision: str  # approved, rejected
    suite_id: str | None = None


class RagTestRequest(BaseModel):
    user_email: str
    query: str = ""
    tenant_scope: str | None = None
    change_permission: bool = False
    delete_document_key: str | None = None
