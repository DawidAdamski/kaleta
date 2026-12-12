---
plan_id: wizard-reminders
title: Wizard — notifications and reminders across all sections
area: wizard
effort: large
roadmap_ref: ../../product/financial-wizard.md#shared-wizard-patterns
status: archived
archived_at: 2026-12-12
deferred_to: q4-2026
---

# Wizard — notifications and reminders across all sections

## Intent

The Financial Wizard deep-dive describes **every section supports
reminders** — Monthly Readiness nudges the user to plan the next
month, Subscriptions prompts periodic reviews, Safety Funds
reminds of missed transfers, Personal Loans nudges as return dates
approach. None of that infrastructure exists yet. Each section
implements its own in-page prompt, but there is no out-of-app
reminder (email, messenger, in-app push) and no central place to
see pending nudges.

Ship a cross-cutting notifications system: one `Notification`
entity with a type, target date, and delivery channel, plus
per-section producers that emit notifications and a shared
dispatcher that delivers them. Settings gets a per-channel config
block.

## Scope

- **Model**: new `Notification` table —
  `id`, `kind` (`monthly_readiness_plan` | `subs_review` |
  `funds_missed_transfer` | `loan_due_soon` | `loan_overdue` |
  `custom`), `title`, `body`, `target_date` (when it should fire),
  `fired_at` (nullable), `delivered_via` (set of channels),
  `dismissed_at` (nullable), `source_kind` (which entity produced
  it: `planned_transaction` / `subscription` / `personal_loan` /
  `reserve_fund` / `system`), `source_id`, `user_id` (nullable in
  single-user MVP but reserved for multi-user future),
  `created_at`.
- **Producer hooks**:
  - Monthly Readiness: emit a `monthly_readiness_plan` reminder
    N days before month-end (configurable; default 5).
  - Subscriptions: emit `subs_review` every N months (default 3).
  - Safety Funds: emit `funds_missed_transfer` if the monthly
    transfer planned date has passed without a matching
    transaction (default 2 days late).
  - Personal Loans: emit `loan_due_soon` 7 days before
    `expected_return_date`, `loan_overdue` the day after.
  - Producers run on a daily scheduler (lightweight cron — see
    below).
- **Scheduler**: an `apscheduler` `BackgroundScheduler` (already a
  compatible dependency; confirm) running one job daily at a
  configurable hour (default 07:00 local). The job calls
  `NotificationService.run_producers()` which executes every
  producer and upserts notifications.
- **Delivery channels** (off-the-shelf for v1):
  - `in_app` — in-app bell icon in the top-right of every page,
    opens a drawer listing unread notifications.
  - `email` — SMTP; per-user from-address, smtp host, port,
    credentials stored in Settings.
  - `messenger` — generic outbound webhook URL (Discord, Slack,
    Telegram via bot); POST JSON `{title, body, source_url}`.
- **Settings** — new tab "Notifications" with:
  - Channel toggles (in-app / email / messenger).
  - SMTP host / port / credentials / from-address (email).
  - Webhook URL (messenger).
  - Per-kind schedule (how many days ahead / cadence).
  - Quiet hours (no delivery between HH:MM and HH:MM).
- **UI: bell icon + drawer** — in the top header, next to the
  theme toggle. Badge with unread count. Drawer lists
  notifications grouped by date, each with title + body + link
  to the source page + "mark read" / "dismiss" actions.
- **API**: `/api/v1/notifications` — list (filterable by
  `fired_at`, `dismissed_at`, `kind`), mark-read, dismiss.
- **Paid-tier AI-generated narratives** are **out of scope**
  (mentioned in the deep-dive as paid-tier); stub the channel but
  don't build the AI producer.
- **Unit tests** — every producer; the scheduler's daily job
  (tested with mocked clock); dispatcher per channel (SMTP
  mocked, webhook mocked).

Out of scope:
- True push notifications (browser Notifications API / service
  worker push) — future plan.
- Per-category / per-merchant alerts.
- Backfill of existing due dates — producers generate
  notifications only from when the system is enabled.
- Internationalised delivery content beyond the EN / PL keys.
- Rate-limit / batching — deliver one notification per event.

## Acceptance criteria

- Creating a `PersonalLoan` with `expected_return_date` 7 days
  from now and toggling notifications on produces a
  `loan_due_soon` notification after the daily job fires.
- The in-app bell shows the badge count and the notification in
  the drawer; clicking the link routes to `/personal-loans`.
- Enabling email with a valid SMTP config delivers the same
  notification to the configured address (verifiable via a
  mocked SMTP in tests; manual verification via a test SMTP
  locally).
- Enabling the messenger webhook posts JSON with the title,
  body, and source URL to the configured webhook.
- Dismissing a notification hides it from the drawer; the same
  reminder is *not* re-emitted for that event within its cadence
  window.
- Quiet hours delay delivery until the window closes (channel
  retries next run).
- The daily scheduler runs without blocking the web server; a
  failure in one producer doesn't halt the others.

Executable checks (run by the DoD gate):

- `uv run pytest tests/integration/test_notifications.py tests/integration/test_notifications_api.py -q -p no:randomly`
- `uv run pytest tests/integration/test_notification_scheduler.py tests/unit/services/test_notification_service.py -q -p no:randomly`
- `uv run pytest tests/e2e/test_notifications.py -q -p no:randomly`

## Touchpoints

- New files:
  - `src/kaleta/models/notification.py`
  - `src/kaleta/schemas/notification.py`
  - `src/kaleta/services/notification_service.py`
    (includes producer registry + channel dispatchers).
  - `src/kaleta/services/scheduler_service.py` — apscheduler setup.
  - `alembic/versions/NNN_add_notifications.py`.
  - `src/kaleta/api/v1/notifications.py`.
- Touched files:
  - `src/kaleta/main.py` — start scheduler in `run_web` /
    `run_app` (not `run_api`).
  - `src/kaleta/views/layout.py` — add bell icon + drawer.
  - `src/kaleta/views/settings.py` — new Notifications tab.
  - `src/kaleta/i18n/locales/{en,pl}.json` — ~40 new keys.
  - `pyproject.toml` — add `apscheduler` if not present; confirm.

## Open questions

1. **Scheduler vs. lazy-on-request** — run the daily job from
   apscheduler, or on every page load if `last_ran_at` is stale?
   Default: **apscheduler** for reliability and low per-request
   cost.
2. **SMTP password storage** — plain text in `app.storage.user`
   or encrypted at rest? Default: **env var fallback + plain in
   storage** (MVP); separate plan for encrypted credentials.
3. **Webhook format** — free-form JSON vs. Slack-compatible
   payload? Default: **generic `{title, body, source_url}`**;
   Slack users can receive it via Slack's "incoming webhook"
   which accepts arbitrary JSON in the `text` if the user
   configures their webhook accordingly.
4. **Unsubscribe per kind** — a user can keep `loan_due_soon` on
   but turn `subs_review` off. Default: **yes**, per-kind toggle
   in the Settings panel.
5. **Persistence of delivered-and-dismissed notifications** —
   keep forever or prune after 90 days? Default: **prune after
   90 days** via a daily housekeeping job.

## Implementation notes

### Decisions (confirmed by the owner, 2026-12-11)

This plan predates ADR-35/38 (user-held encryption, one schema per family,
households). Where its prose disagreed with `docs/privacy.md` the owner
decided:

1. **Content without the data key.** The daily job runs with no member
   signed in, so no data key: it cannot read `counterparties.name`,
   `subscriptions.name`, `reserve_funds.name` or `planned_transactions.name`.
   A notification stores no free text — only its kind, the source it points
   at, the event date and, where one exists, an amount and currency (all in
   the clear by design). Title and body are rendered from i18n templates at
   display or delivery time. `title` / `body` columns are therefore dropped
   from the model.
2. **SMTP password.** Never plain text: a family's own SMTP password and
   webhook URL are `EncryptedString` (encrypted under `KALETA_SECRET_KEY`,
   like the TOTP secret), not `EncryptedText` — the background job has to
   read them without a data key.
3. **Channels on a hosted instance.** v1 delivers in-app, and e-mail through
   the operator's `KALETA_SMTP_*` to the member's own address. A family's
   own SMTP server and the messenger webhook exist only when the instance
   sets `KALETA_NOTIFY_CUSTOM_CHANNELS=true` (default off); even then a host
   that resolves to a private, loopback, link-local or reserved address is
   refused.
4. **Scheduler.** No `apscheduler`: the same per-family asyncio task as the
   three existing schedulers (`subscription_settlement_scheduler.py`
   pattern), started in `main.py` next to them. It ticks hourly: producers
   run once a day after the family's configured hour, delivery runs every
   tick (so quiet hours delay delivery by hours, not a day).
5. **Who.** A notification belongs to the family; read / dismissed /
   delivered is recorded per member, and each member sets their own
   channels, kind toggles and quiet hours. The schedule (lead days, cadence,
   hour) and the on/off switch are the family's.
6. **Loans** use `PersonalLoan.due_at` (the plan's `expected_return_date`
   does not exist); a loan without `due_at` gets no reminder.
7. **`funds_missed_transfer` is out of v1.** `ReserveFund` has no planned
   monthly transfer date to miss; it would need matching a recurring planned
   transfer to the fund's account. Recorded in `docs/plans/chores.md`.


### Implementation decisions

- **Open questions.** (1) Scheduler: owner decision 4 above, not
  `apscheduler`. (2) SMTP password: owner decision 2, encrypted.
  (3) Webhook format: the plan's default, generic
  `{title, body, source_url}` (`source_url` is `KALETA_PUBLIC_URL` plus the
  page path). (4) Per-kind toggle: yes, per member (`muted_kinds`).
  (5) Pruning: yes, 90 days after `target_date`, in the same daily step as
  the producers.
- **No `title` / `body` columns** (owner decision 1). The plan's model
  listed them, but stored text would need the data key. ADR-41 records the
  design.
- **The links follow the real routes.** The acceptance criterion says
  `/personal-loans`; the page is `/wizard/personal-loans`. Monthly
  readiness links to `/wizard/monthly-readiness`, subscriptions to
  `/wizard/subscriptions`.
- **Producer windows** keep pruning safe and avoid a backlog:
  - `loan_due_soon`: from N days before `due_at` (default 7) until `due_at`.
  - `loan_overdue`: from the day after `due_at` for 7 days.
  - `monthly_readiness_plan`: the last N days of the month (default 5,
    so from the 27th of a 31-day month),
    unless the next month's `MonthlyReadiness.ready_at` is set.
  - `subs_review`: the first 7 days of every N-month period (default 3),
    only when an active subscription exists. Periods are counted in
    absolute months (`year*12 + month`). They line up with January when N
    divides 12 (1, 2, 3, 4, 6, 12); with N = 5 a period may start in, say,
    November.

  The loan amount is the principal minus repayments.
- **Stale loan reminders.** Once a loan is settled or deleted, its
  reminder is no longer shown or delivered (`stale_sources`); it stays in
  the table until it is pruned.
- **Delivery** gives up on reminders older than 3 days, so turning e-mail
  on does not flood the inbox with the backlog. A failing channel is
  retried every hourly tick inside that window. Sent e-mails and posts are
  recorded on the receipt, so nothing is sent twice.
- **Members to deliver to** come from the registry (`tenant_members`,
  active, with a `user_id`), with their registry e-mail. The settings tab
  shows the tenant `users.email`; the two are the same address (the
  member's login).
- **Reading settings never writes.** A family that never opened the tab
  has no row; the hourly job reads the defaults (off).
- **Audit log.** `notification_preferences` (secrets), `notifications`
  and `notification_receipts` (keyless bookkeeping written by the job) are
  in `db.audit._SKIP_TABLES`, alongside `user_mfa`. Without that,
  `json.dumps` of the `quiet_*` `time` values also failed.
- **Language codes never become a path.** `?lang=` on the API reaches the
  catalog. The catalog maps the codes of the files shipped in `locales/`
  (`en`, `pl`) to those files and reads English for anything else, so the
  request only selects a known file (first found by the cross-family
  critic sample; a regex guard was replaced by this allowlist after
  CodeQL `py/path-injection` flagged it on the PR).
- **i18n split.** `kaleta.i18n.t` imports NiceGUI, which the service
  layer must not (import-linter). The catalog moved to
  `kaleta.i18n.catalog` (`translate(lang, key)`); `t` delegates to it.
- **Clear-all** deletes notifications and receipts with the data (they
  point at loans by id, without a foreign key). Settings and preferences
  are configuration and stay. The backup round-trip helper seeds all four
  tables.
- **Language** of delivered messages is the member's UI language, saved
  with their preferences (default `en`).
- **Time zone.** The run hour and quiet hours use the server's local time
  (`datetime.now()`). There is no per-family time zone yet.
- **Tests.**
  - Integration: `tests/integration/test_notifications.py` (producers,
    view, delivery, saving) and `test_notifications_api.py`.
  - The hourly job across families: `test_notification_scheduler.py`.
  - Unit: `tests/unit/services/test_notification_service.py`.
  - E2E: `tests/e2e/test_notifications.py` (bell, settings tab).
- **Rollback expires rows.** After a producer or a member fails, the
  session rolls back, and that expires every loaded row. Lazy-loading one
  under asyncio fails, so `run_producers` reads the settings again and the
  dispatcher reads the due notifications again before going on. Tests
  break the first producer and the first member to check this.
- **E2E bell fix.** "Open" refreshed the list before navigating, which
  deleted the clicked button and with it the client context `navigate`
  needs. It now marks the reminder read, closes the drawer and navigates.

## Implementation

Landed on 2026-12-12 (PR #478).

| SHA | Author | Date | Message |
|---|---|---|---|
| `76ba5fa6` | Dawid Adamski | 2026-12-12 | Merge pull request #478 from DawidAdamski/plan/wizard-reminders |

**Files changed:**
- alembic/versions/6f5e8d9a660c_notifications.py
- docs/adr/041-keyless-reminders.md
- docs/architecture.md
- docs/bdd.md
- docs/harness/runs/wizard-reminders.jsonl
- docs/plans/chores.md
- docs/plans/wizard-reminders.md
- docs/privacy.md
- docs/tech-stack.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/notifications.py
- src/kaleta/config/settings.py
- src/kaleta/db/audit.py
- src/kaleta/i18n/__init__.py
- src/kaleta/i18n/catalog.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/models/__init__.py
- src/kaleta/models/notification.py
- src/kaleta/schemas/notification.py
- src/kaleta/services/__init__.py
- src/kaleta/services/data_service.py
- src/kaleta/services/notification_scheduler.py
- src/kaleta/services/notification_service.py
- src/kaleta/views/components/notification_bell.py
- src/kaleta/views/layout.py
- src/kaleta/views/settings/notifications_tab.py
- src/kaleta/views/settings/page.py
- tests/backup_helpers.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_notifications.py
- tests/integration/test_notification_scheduler.py
- tests/integration/test_notifications.py
- tests/integration/test_notifications_api.py
- tests/unit/services/test_notification_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
