---
adr_id: "041"
title: "Reminders Without the Data Key: Keyless Notifications, Per-Member Delivery"
status: accepted
---

# ADR-41: Reminders Without the Data Key — Keyless Notifications, Per-Member Delivery

- **Context**: Every wizard section is meant to remind the user of
  something: plan next month, review subscriptions, chase a loan that is
  due (`docs/product/financial-wizard.md`, plan `wizard-reminders`). A
  reminder has to be written and sent when nobody is signed in. Under
  ADR-35 that means without the data key: the job cannot read a loan's
  counterparty, a subscription's name or a fund's name, and cannot write
  anything under that key either. On a hosted instance, e-mail and webhook
  delivery also mean the server connecting to hosts its users pick. The
  owner settled these points on 2026-12-11.

- **Decision**:
  - **A notification holds no free text.** `notifications` keeps the
    kind, which row it is about (`source_kind`, `source_id`), the event
    date, the day it shows, and where there is one an amount, currency and
    a plain variant (a loan's direction). All of these are already in the
    clear by design. Title and body are rendered from i18n templates in the
    reader's language when the reminder is shown or sent. Producers select
    clear columns only, never an entity with an encrypted column.
  - **The event is the unique key.** (kind, source, event date) is unique,
    and a producer writes only inside a short window around its event, so
    a reminder is written once and a dismissed one never comes back.
    Pruning after 90 days is safe because every window is shorter.
  - **The family owns the reminder; the member owns what happens to it.**
    Read, dismissed, e-mailed and posted are `notification_receipts` per
    member. Channels, muted kinds, quiet hours and language are
    `notification_preferences` per member. The on/off switch and the
    schedule are the family's `notification_settings`.
  - **Delivery channels.** In-app (a bell with a drawer) and e-mail through
    the operator's `KALETA_SMTP_*` to the member's own address. A member's
    own SMTP server and a messenger webhook exist only with
    `KALETA_NOTIFY_CUSTOM_CHANNELS=true`. Even then, a host that resolves to
    a private, loopback, link-local or reserved address is refused when it
    is saved and again before each connection, and a webhook must be HTTPS
    with redirects off.
  - **Secrets under the instance key.** A member's SMTP password and
    webhook URL are `EncryptedString` (under `KALETA_SECRET_KEY`), as the
    TOTP secret is. The background job has to read them with no data key.
    `notification_preferences` is kept out of the audit log for the same
    reason `user_mfa` is.
  - **Scheduling.** One asyncio task in web mode, the same shape as the
    other per-family schedulers, ticks hourly. Producers run once a day
    from the family's run hour (`last_produced_on`); delivery runs every
    tick, so quiet hours delay a reminder by hours, not by a day. A failing
    family, producer, member or channel is logged and the rest go on.

- **Rationale**: Reminders are about *when* and *how much*, which is
  exactly what ADR-35 leaves readable. Rendering at read time keeps the
  stored row language-neutral and lets every member read it in their own
  language. Gating custom hosts at the instance keeps the hosted default
  free of server-side requests to user-chosen hosts.

- **Alternatives considered**:
  - *Store the rendered text, encrypted.* It needs the data key at write
    time, which the job does not have.
  - *Generate reminders lazily on page load.* There would be no e-mail or
    webhook for a member who does not open the app, which is the point of
    a reminder.
  - *`apscheduler`.* It is a new dependency for one hourly loop that the
    codebase already writes three times.
  - *A plain-text SMTP password in storage* (the plan's first default). It
    would be readable in every backup and dump.

- **Consequences**:
  - A reminder cannot name who owes the money, only how much and when.
    The link leads to the page where the names are.
  - `funds_missed_transfer` is not built. A reserve fund has no planned
    monthly transfer date to miss, so it waits for a plan of its own.
  - Between the guard's DNS check and the connection, an answer can still
    change (DNS rebinding). With the custom channels off by default, this
    window is accepted.
