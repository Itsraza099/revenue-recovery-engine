import pytest

from recovery.signature import SignatureError, sign, verify

SECRET = "whsec_test"
BODY = b'{"id":"evt_1"}'
NOW = 1_700_000_000


def test_valid_signature_passes() -> None:
    verify(BODY, sign(BODY, SECRET, NOW), SECRET, now=NOW)


def test_tampered_body_fails() -> None:
    header = sign(BODY, SECRET, NOW)
    with pytest.raises(SignatureError, match="does not match"):
        verify(b'{"id":"evt_2"}', header, SECRET, now=NOW)


def test_wrong_secret_fails() -> None:
    with pytest.raises(SignatureError):
        verify(BODY, sign(BODY, "whsec_other", NOW), SECRET, now=NOW)


def test_old_request_is_rejected_as_replay() -> None:
    with pytest.raises(SignatureError, match="replay"):
        verify(BODY, sign(BODY, SECRET, NOW), SECRET, now=NOW + 301)


@pytest.mark.parametrize("header", [None, "", "v1=abc", "t=notanumber,v1=abc"])
def test_malformed_header_fails(header: str | None) -> None:
    with pytest.raises(SignatureError):
        verify(BODY, header, SECRET, now=NOW)
