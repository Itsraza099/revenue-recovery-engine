import pytest
from pydantic import ValidationError

from recovery.schemas import FailureReason, RecoveryDraft

GOOD = {
    "failure_reason": "card_expired",
    "urgency": "medium",
    "email_subject": "Your card has expired",
    "email_body": "Hi, your card on file has expired. Please update it here: {{update_link}}",
    "confidence": 0.9,
}


def test_valid_llm_output_parses() -> None:
    assert RecoveryDraft.model_validate(GOOD).failure_reason is FailureReason.CARD_EXPIRED


@pytest.mark.parametrize(
    "change",
    [
        {"failure_reason": "made_up_reason"},
        {"confidence": 1.5},
        {"extra_field": "not allowed"},
        {"email_body": "too short"},
        {"email_body": "Your card expired, please update it in your account settings."},
        {"email_body": "Update your card at https://evil.example/pay {{update_link}}"},
        {"email_subject": "Pay now at www.evil.example"},
    ],
)
def test_invalid_llm_output_is_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RecoveryDraft.model_validate(GOOD | change)


def test_json_schema_is_available_for_the_prompt() -> None:
    schema = RecoveryDraft.model_json_schema()
    assert schema["additionalProperties"] is False
    assert "failure_reason" in schema["required"]
