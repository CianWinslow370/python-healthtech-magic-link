"""Magic-link appointment notification service."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Callable
from urllib import error, request


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiHttpClient:
    def __init__(self, key: str, opener: Callable[..., Any] | None = None):
        self.key = key
        self.opener = opener or request.urlopen
        self.base_url = "https://api.infrai.cc/v1"

    def _request(self, method: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        for attempt in range(3):
            req = request.Request(self.base_url + path, data=body, headers=headers, method=method)
            try:
                with self.opener(req, timeout=10) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except error.HTTPError as exc:
                status = exc.code
                envelope = json.loads(exc.read().decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                if status == 429 and attempt < 2:
                    retry_after = response.headers.get("Retry-After", "1") if "response" in locals() else "1"
                    time.sleep(float(retry_after) if retry_after.replace(".", "", 1).isdigit() else 2**attempt)
                    continue
                raise InfraiError(detail.get("code", "REQUEST_REJECTED"), detail, status)
            return envelope
        raise InfraiError("RETRY_EXHAUSTED", {"status": 429}, 429)

    def session_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/auth/session/create", payload)

    def email_send(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/email/send", payload)


def _namespaced(client: InfraiHttpClient) -> SimpleNamespace:
    return SimpleNamespace(
        auth=SimpleNamespace(session=SimpleNamespace(create=client.session_create)),
        email=SimpleNamespace(send=client.email_send),
    )


@dataclass(frozen=True)
class AppointmentRequest:
    patient_id: str
    email: str
    appointment_id: str
    appointment_status: str
    appointment_time: str


@dataclass(frozen=True)
class MagicLinkResult:
    appointment_id: str
    session_id: str
    message_id: str


def send_appointment_magic_link(
    appointment: AppointmentRequest, client: InfraiHttpClient | None = None
) -> MagicLinkResult:
    if appointment.appointment_status != "confirmed":
        raise ValueError("a magic link is sent only for a confirmed appointment")
    active_client = client or InfraiHttpClient(os.environ["INFRAI_API_KEY"])
    infrai = _namespaced(active_client)
    request_id = uuid.uuid5(uuid.NAMESPACE_URL, appointment.appointment_id).hex
    session = infrai.auth.session.create(
        {"user_id": appointment.patient_id, "method": "magic_link", "require_mfa": False}
    )
    session_data = session.get("data", {})
    session_id = session_data.get("session_id", "")
    message = infrai.email.send(
        {
            "to": appointment.email,
            "subject": "Your appointment sign-in link",
            "html": (
                f"<p>Sign in to review your appointment on {appointment.appointment_time}.</p>"
                f"<p>Session reference: {session_id}</p>"
            ),
        }
    )
    return MagicLinkResult(
        appointment_id=appointment.appointment_id,
        session_id=session_id,
        message_id=message.get("data", {}).get("message_id", request_id),
    )


def main() -> None:
    appointment = AppointmentRequest(
        patient_id="patient_42",
        email=os.environ["MAGIC_LINK_RECIPIENT"],
        appointment_id="appointment_2026_11_01",
        appointment_status="confirmed",
        appointment_time="2026-11-05 09:30",
    )
    result = send_appointment_magic_link(appointment)
    print(json.dumps(result.__dict__, indent=2))


if __name__ == "__main__":
    main()
