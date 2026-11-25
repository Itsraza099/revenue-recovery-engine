"""The exact JSON shape the LLM must return for each failed payment.

The model is given this JSON schema and its reply is validated against it. Anything that
doesn't fit (missing fields, extra fields, a made-up failure reason) is rejected and
retried, never shown to a reviewer or sent to a customer.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FailureReason(StrEnum):
    INSUFFICIENT_FUNDS = "insufficient_funds"
    CARD_EXPIRED = "card_expired"
    CARD_DECLINED = "card_declined"
    AUTHENTICATION_REQUIRED = "authentication_required"
    UNKNOWN = "unknown"


class RecoveryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    failure_reason: FailureReason
    urgency: Literal["low", "medium", "high"]
    email_subject: str = Field(min_length=5, max_length=120)
    email_body: str = Field(min_length=20, max_length=2000)
    confidence: float = Field(ge=0, le=1, description="Model's confidence in failure_reason")
