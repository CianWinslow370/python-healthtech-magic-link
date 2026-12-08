import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from src.magic_link_service import AppointmentRequest, InfraiError, send_appointment_magic_link


class FakeClient:
    def __init__(self):
        self.session_payload = None
        self.email_payload = None

    def session_create(self, payload):
        self.session_payload = payload
        return {"ok": True, "data": {"session_id": "session_7"}, "error": None, "metadata": {}}

    def email_send(self, payload):
        self.email_payload = payload
        return {"ok": True, "data": {"message_id": "message_7"}, "error": None, "metadata": {}}


def test_confirmed_appointment_creates_session_and_sends_safe_notice():
    fake = FakeClient()
    appointment = AppointmentRequest("patient_7", "p@example.com", "appt_7", "confirmed", "tomorrow")

    result = send_appointment_magic_link(appointment, fake)

    assert result.session_id == "session_7"
    assert fake.session_payload == {"user_id": "patient_7", "method": "magic_link", "require_mfa": False}
    assert fake.email_payload["to"] == "p@example.com"
    assert "tomorrow" in fake.email_payload["html"]


def test_unconfirmed_appointment_does_not_call_infai():
    fake = FakeClient()
    appointment = AppointmentRequest("patient_7", "p@example.com", "appt_8", "requested", "tomorrow")

    with pytest.raises(ValueError):
        send_appointment_magic_link(appointment, fake)

    assert fake.session_payload is None
    assert fake.email_payload is None
