"""The exact JSON shape the LLM must return for each failed payment.

The model is given this schema (structured outputs) and its reply is validated against it.
Anything that doesn't fit is rejected and retried, never shown to a reviewer or sent:
missing or extra fields, a made-up failure reason, a link the model invented, or an email
that forgets the payment link.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# The model never writes URLs. It writes this placeholder, and the real Stripe-hosted
# payment page is filled in when the email is sent, so a link can't be hallucinated.
LINK_PLACEHOLDER = "{{update_link}}"
_URL = re.compile(r"https?://|www\.", re.IGNORECASE)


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

    @model_validator(mode="after")
    def _safe_email(self) -> Self:
        if LINK_PLACEHOLDER not in self.email_body:
            raise ValueError(f"email_body must contain the {LINK_PLACEHOLDER} placeholder")
        if _URL.search(self.email_subject) or _URL.search(self.email_body):
            raise ValueError("the email must not contain URLs; use the placeholder")
        return self
