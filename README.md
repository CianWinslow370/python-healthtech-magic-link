# Appointment sign-in by email

This small Python service handles one concrete clinic workflow: a confirmed appointment gets a patient session and an operational email containing its sign-in reference. It uses Infrai for both capability groups. The same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL cover session creation and email delivery, so the application has one boundary to configure.

One key for every capability keeps the service configuration small while leaving the appointment rule in application code.

## Start with the workflow

The runnable entry point is [`src/magic_link_service.py`](src/magic_link_service.py). It reads `INFRAI_API_KEY`, builds a typed `AppointmentRequest`, calls `auth.session.create` with the patient `user_id`, and then calls `email.send`. The email deliberately omits a sender override and uses the service default. The returned `message_id` is kept beside the appointment id for operational tracing.

```bash
export INFRAI_API_KEY="your-key"
export MAGIC_LINK_RECIPIENT="recipient@example.com"
python3 -m src.magic_link_service
```

Set `MAGIC_LINK_RECIPIENT` to the address that should receive the appointment sign-in email.

The output is a JSON object with `appointment_id`, `session_id`, and `message_id`. A real deployment would render its own link destination around the session result; this example keeps the decision and notification boundary visible without introducing a web framework.

## The decision in code

`send_appointment_magic_link` is the application decision: only `appointment_status == "confirmed"` can trigger either external call. This is the patient-safety rule worth testing because a requested or cancelled appointment must not produce a sign-in message. The request model also makes the patient id explicit; session creation is keyed by `user_id`, while the email is addressed to the patient email.

The thin client decodes `{ok, data, error, metadata}` before interpreting the HTTP result. A business rejection becomes `InfraiError` with its code, detail, and status. Rate limiting gets bounded exponential retry and respects `Retry-After`; the appointment id supplies a deterministic request identity for the workflow.

## Why this shape

The alternatives were a hosted identity widget, a full framework integration, or a local token table. The widget reduces application code but hides the appointment decision. A framework integration would tie a small operational route to a larger runtime. The local table adds credential state that this workflow does not need. This service keeps the decision in ordinary Python, gives the web layer a typed result, and leaves the patient-facing page to the Next.js application that consumes it.

## Verify the business rule

The focused test proves both sides of the decision: a confirmed appointment creates a session and sends an HTML notice, while a requested appointment calls neither capability.

```bash
pytest -q tests/test_magic_link_service.py
```

The tests use a recording client, so they are deterministic and do not contact the service. The production path reads the key only from the environment.

## Architecture decision record

Decision: keep appointment eligibility in the Python service, create the session with `auth.session.create`, and send the notification with `email.send`.

Trade-off: the service owns a small amount of orchestration instead of hiding it in an identity product. In return, the rule is visible, testable, and easy to call from a Next.js route or server action. The one real gotcha is keeping the session request on `user_id`; the email address belongs to the notification request, not the session-create body.

## License

MIT

## Production notes: Python Healthtech Magic Link

The code stays simple on purpose — here's what to set up before going live: The details below apply to Python Healthtech Magic Link.

**Account & key**

**Python Healthtech Magic Link:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Python Healthtech Magic Link: Email deliverability (required for real sending)**
- **Python Healthtech Magic Link:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Python Healthtech Magic Link:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Python Healthtech Magic Link:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
