---
plan_id: spa-identity-wave-a
title: Port Settings, wave A (the tabs without secrets)
area: frontend
effort: large
status: archived
archived_at: 2027-01-01
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port Settings, wave A (the tabs without secrets)

Parent: [spa-screens-identity](../spa-screens-identity.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/identity.md#page-settings`.

## Intent

Settings is the largest screen left (XL, 45 API gaps). Its eleven tabs fall in
two kinds: nine that hold preferences and family data, and two (Household,
Security) that take passphrases, two-factor codes and step-up. This wave moves
the nine tabs, except account deletion, to the Vue SPA. Wave B takes Household,
Security and account deletion; wave C the sign-in pages and unlock; wave D the
admin page.

The tabs are independent of each other, so the wave runs as five lanes in
parallel, one per group of tabs, each with its own API, page, tests and deleted
view files.

## Routing during the wave

The SPA serves `/settings/{tab}` (one entry in `PORTED_PATHS`, one inventory
row). NiceGUI keeps `/settings` for the tabs not yet ported.

- The SPA page shows all eleven tabs in today's order. A tab that is not ported
  is a plain link to `/settings?tab=<name>`, a full page load into NiceGUI.
- `/settings` and `/settings?tab=<name>` of a ported tab answer a 302 to
  `/settings/<name>`; a bare `/settings` goes to `/settings/general`. Existing
  links (sidebar, `?tab=` links in toasts and e-mails) keep working.
- The NiceGUI page drops the panels of ported tabs; its tab bar links them to
  the SPA paths.
- An unknown `/settings/<name>` goes to `/settings/general`, as `?tab=` does today.

Wave B ends this: `/settings` itself becomes the SPA's and the redirects go.

## Lanes

Five lanes, each in its own worktree with its own PostgreSQL, as in
`spa-import-wave-b`. L1 pushes the page shell first (the routing above, the tab
bar, an empty panel per tab); the other lanes build their API meanwhile and
rebase on the shell before they write their panel. The coordinator merges L1
first, then the others in the order they finish.

Every write goes through the cookie session with its CSRF token, as
`PATCH /session` does; a bearer token cannot change a browser's preferences.
Every write has a refusal test (no session, a foreign family's id).

- **L1 Preferences** (General, Appearance, Features with the payee
  auto-merge panel; the shell):
  - Read and write every preference of these tabs through the session API,
    next to the ones `PATCH /session` already takes. The store stays
    `app.storage.user` behind a store class per area, like
    `auth/ledger_preferences.py`; moving preferences to the database is
    `spa-session-store`'s question.
  - Defaults, clamps and fallbacks move from `views/settings/constants.py` and
    `user_prefs.py` into request and response schemas (the inventory rules on defaults, clamping,
    widget ranges, the stale default account and the auto-merge threshold).
  - `POST /session/getting-started/reset`: one write for the two keys.
  - `POST /payees/merges/scan`: runs `PayeeMergeService.scan` with the stored
    threshold only when auto-merge is on, answers merged and proposal counts.
  - Language, currency, theme and weekly grouping changes reload the SPA's data
    instead of the page.
- **L2 Import rules and History**:
  - The Import tab over the existing `PUT` and `DELETE /import-rules/{id}`.
  - `GET /audit` (the page of entries with the member who made each change and
    whether the family is a household), `POST /audit/{id}/revert`,
    `DELETE /audit`. Revert answers 404 for an unknown entry and 409 for one
    already reverted; today the service returns silently.
- **L3 About and Privacy**:
  - `GET /instance` (version, mode, whether encryption is on, available
    languages). The debug sections only while `KALETA_DEBUG` is on, with their
    masking on the server; otherwise 404.
  - `GET`, `POST` and `DELETE /bug-reports`: the member's own newest 20, filing
    with optional log lines and the scheduled delivery, withdrawing one's own.
    Refused while `KALETA_BUG_REPORTS_ENABLED` is off. The GitHub issue link is
    built on the server and never carries the description or log lines.
  - The member's `events_enabled` opt-out.
  - The bug report dialog is used by NiceGUI's error tray too; it stays for the
    NiceGUI pages until they are gone, and the SPA gets its own.
- **L4 Notifications**:
  - `GET` and `PUT /notifications/settings` (the family's schedule) and
    `GET` and `PUT /notifications/preferences` (the member's channels). The
    response says only whether a webhook or SMTP password is set, never its
    value; a blank one in a request keeps it.
  - One write per form, so a refused webhook does not leave half a save.
  - The inventory rules of the tab (mute kinds, e-mail readiness, no
    address means e-mail off, quiet hours, port 587, reminder locale) move into
    `NotificationService` and its schemas.
- **L5 Data** (without account deletion):
  - Currency rates: `GET /currency-rates` for the pairs relevant to the
    member's default currency, `POST` with `also_inverse`, `DELETE` of the
    family's own rates only (NBP rows answer 404), `POST /currency-rates/nbp`
    with the instance-wide 15-minute throttle and the remaining time in the
    refusal.
  - Backup: `GET /backup` downloads the ZIP with its filename,
    `POST /backup/restore` takes a multipart ZIP; size (100 MB) and type
    checked on the server, a file that is not a ZIP is a `ValidationError`, not
    a 500.
  - `GET /transactions/export.csv` over `export_ledger_csv` (formula-safe since
    #604).
  - `POST /data/clear` with the typed word `DELETE` checked on the server.
  - Example data: `GET /data/seed` (status and the ordered seeders),
    `POST /data/seed` (additive), `POST /data/seed/reset` (wipe and reseed).
    An unknown seeder key is refused, not ignored.
  - Who may restore, clear and reseed stays as today; each gets a refusal test.

Each lane, for its tabs: the panel in `web/src/screens/settings/`, the end-to-end
tests of those tabs ported, the view files deleted, the scenarios' wording
updated where it names a NiceGUI control.

## Scope

- In: the API above with integration tests; the nine tabs in the SPA; the
  routing above; the old tab files deleted; their e2e tests ported; the inventory
  updated.
- Not in scope: Household, Security, the data passphrase card and account
  deletion (wave B); sign-in, unlock, admin; moving preferences to the database;
  new features; a new look (Settings has no artboard: the panels follow the
  ported screens' components and `spa-text-*` sizes).

## Acceptance criteria

- `test ! -e src/kaleta/views/settings/general_tab.py`
- `test ! -e src/kaleta/views/settings/appearance_tab.py`
- `test ! -e src/kaleta/views/settings/features_tab.py`
- `test ! -e src/kaleta/views/settings/payee_automerge.py`
- `test ! -e src/kaleta/views/settings/import_tab.py`
- `test ! -e src/kaleta/views/settings/history_tab.py`
- `test ! -e src/kaleta/views/settings/about_tab.py`
- `test ! -e src/kaleta/views/settings/privacy_tab.py`
- `test ! -e src/kaleta/views/settings/notifications_tab.py`
- `test ! -e src/kaleta/views/settings/data_tab.py`
- `test ! -e src/kaleta/views/settings/example_data_section.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the nine tabs on the trial app and accepts their look and behaviour.

## BDD

No new ids. The scenarios of the nine tabs move to the SPA with their tests;
KAL-BUG-005 and KAL-PID-014, still `@manual`, are automated before their tabs
are ported. A scenario whose wording names a NiceGUI control keeps its meaning
and gets the new control's name.

## Open questions

- Four controls are saved but read by nothing: `date_format`, `week_start`,
  `number_format` and `event_retention_days` (the purge uses the instance
  setting). Default: drop them and their keys; the owner can ask for them back
  as a feature that works.
- The routing above keeps two Settings pages for the length of the wave.
  Default: as above; the alternative, porting all eleven tabs in one release,
  would hold the nine simple tabs back behind the security work.
- An invalid or empty rate date becomes today without a word. Default: the
  request schema refuses it.
- Account deletion shows on self-hosted instances too, while KAL-TEN-009 speaks
  of hosted accounts. Default: decided in wave B, which ports it.

## Touchpoints

- `src/kaleta/api/v1/` (`session.py`, `payees.py`, new `audit.py`,
  `instance.py`, `bug_reports.py`, `currency_rates.py`, `backup.py`, `data.py`;
  `notifications.py`, `transactions.py`), `src/kaleta/schemas/`,
  `src/kaleta/services/`, `src/kaleta/auth/*_preferences.py`
- `web/src/screens/settings/`, `web/src/screens.ts`, `src/kaleta/spa.py`,
  `src/kaleta/views/settings/`
- `tests/integration/`, `tests/e2e/`, `docs/bdd.md`,
  `docs/architecture/screens/identity.md`, `docs/architecture/screen-inventory.md`

`security-auditor` runs on L3 (uploads of log lines) and L5 (backup upload,
clear, restore) before their merge.

## Implementation notes

### Lane L1 notes

- Shell: `/settings/{tab}` is one entry of `PORTED_PATHS` with its own handler in
  `spa.py`. The tabs and their order are `SETTINGS_TABS`, the ported ones
  `SETTINGS_PORTED_TABS`; `settings_tab_path` decides the 302 of NiceGUI's
  `/settings`. A tab's panel is one line in `web/src/screens/settings/panels.ts`,
  and `web/tests/settings.test.ts` holds it to the ported set (exported to
  `shared.ts` as `settingsTabs`).
- Open question 1, the default: `date_format`, `week_start` and `number_format` are
  dropped with their controls and locale keys. `event_retention_days` is a control
  of the Privacy tab (L3): its constant stays in `views/settings/constants.py` until
  L3 ports Privacy without it. About's debug list still names the three dropped keys
  (also L3).
- The preferences go through `PATCH /session` (no second route): the request schema
  takes the ranges the old widgets had (`schemas/settings_preferences.py`), the store
  is `auth/settings_preferences.py` over the same `app.storage.user` keys, and
  `GET /session` answers the four values it lacked. A refused field shows at its
  input; nothing of a refused request is kept.
- The housekeeping window was "more than 0" for its reader and 30 to 1825 in the
  widget; the request takes 30 to 1825, the reader is unchanged.
- `POST /payees/merges/scan` and `POST /session/getting-started/reset` are cookie
  only (`get_browser_user_id`): the threshold and the Setup section belong to a
  browser.
- Deviation: changing the language still reloads the page. Every text of the shell,
  Quasar's language pack and `<html lang>` follow it, and `t()` is not reactive.
  Currency, weekly grouping and theme read the session again instead.
- `views/auto_post.py` now reads its switch through `SettingsPreferenceStore` and its
  window through `overdue_window_days` (capped at 180, as the API caps it).

### Lane L2 notes
- `GET /audit` answers `{entries, household, max_entries}`; each entry carries
  `member_name` only in a household (a family of one gets `null`), so the rule
  "say who only when there is more than one" lives in `AuditService.history`.
- Revert refusals, all with a `message_key` under `errors.audit`: 404
  `not_found`; 409 `already_reverted`; 409 `not_revertible` for `AUTH` rows
  (sign-ins, tokens), which the history lists but which record no change; 409
  `revert_failed` when the database refuses (a foreign key gone, the row's id
  taken), after a rollback so nothing is half done.
- Reverting a DELETE or UPDATE wrote the snapshot's JSON strings back into date,
  numeric and enum columns, which asyncpg refuses (a 500 in the API, a toast in
  NiceGUI). The revert now gives the values their column types back; columns
  dropped since are left out.
- Revert and clear take the browser session only (`get_browser_user_id`:
  cookie and CSRF token); a bearer token gets 401, as for every write this plan
  adds. `GET /audit` reads with either.
- Only changes to ledger tables are revertible: `REVERTIBLE_TABLES` in
  `audit_service.py` is an allow-list. Reverting an `api_tokens` UPDATE would
  have un-revoked a token (also one revoked when its member was removed)
  without step-up; members, tokens, two-factor, preferences and notification
  channels answer 409 `not_revertible`. A test fails when any model table is
  neither on the list nor named as access state. Each entry says `revertible`,
  so the panel shows Revert only where it can work.
- An INSERT or UPDATE whose row is gone answers 409 `record_gone` and stays
  unreverted (it used to be marked reverted with nothing changed). A locked
  family's revert still answers 423, not 409.
- A bearer request records the token's `last_used_at` as an UPDATE of
  `api_tokens`, so an API client always sees fresh entries in the history.
- Import tab: `PUT /import-rules/{id}` refused an explicit `null` for a
  NOT NULL field only at the database (500); it is now a 422 on the field.
  `GET` and `DELETE` of a missing rule answer `errors.import_rule.not_found`
  like `PUT`. A blank pattern and a gone account are refused at their field
  with the service's keys (`pattern_empty`, `account_not_found`), so the edit
  dialog stays open with the error. Deleting asks first (the SPA's `ConfirmDialog`), which the
  NiceGUI tab did not.
- `settings.import_rule_pattern_required`, `settings.import_rule_account_required`
  and the top-level `audit.revert_failed` went with the NiceGUI tabs: the API
  says what is missing, and a refusal's own message is shown.

### Lane L4 notes

- Routes: `GET`/`PUT /notifications/settings` and `GET`/`PUT /notifications/preferences`.
  Reads accept a bearer token (the member's own data); writes need the cookie session
  with its CSRF token (`get_browser_user_id`), so a token is refused with 401.
- Two forms, two Save buttons: the family's schedule and the member's channels are
  separate writes, each one commit. `update_preferences` now checks the messenger's
  webhook before it touches the row, so a refusal keeps nothing.
- Quiet hours with one end only are refused at the missing field
  (`errors.notification.quiet_hours_both`); the old tab dropped both without a word.
  New scenario KAL-NTF-020.
- An empty number in the family's form is refused at its field; the old tab saved 0
  for the run hour and 1 for the others. The forms are `novalidate`: the API judges
  every field, so a browser check of a folded SMTP field cannot stop a save silently,
  and the SMTP section unfolds when one of its fields is refused.
- An empty SMTP port keeps the saved one, as the old tab did; the answer shows it.
- E-mail without an address is saved as off, as the old tab did (the checkbox is
  disabled); not a refusal.
- While own channels are not allowed, a value in the messenger, webhook or SMTP fields
  is refused at its field (`custom_channels_off`), as KAL-NTF-008 says; blank ones pass,
  and the SPA leaves those fields out then. What is stored stays.
- The webhook address cannot be cleared from the form (blank keeps it), as before;
  turning the messenger off stops it.
- The reminder locale is the session's language, read on the server.
- A webhook address that does not parse (`https://[abc`, a port past 65535) is the
  `webhook_https` refusal at `webhook_url`, not a 500.
- Refusals of a webhook or SMTP host now carry `field` (`webhook_url`, `smtp_host`)
  through `OutboundHostGuard.check_field`; `check` keeps its signature for the tests
  that replace it.

### Lane L5 notes
- Routes: `GET`/`POST /currency-rates`, `DELETE /currency-rates/{id}`,
  `POST /currency-rates/nbp`, `GET /backup`, `POST /backup/restore`,
  `POST /data/clear`, `GET`/`POST /data/seed`, `POST /data/seed/reset`.
- The ledger CSV already had a route, `GET /transactions/export`; the panel links to
  it instead of adding `/transactions/export.csv`.
- Restore takes the ZIP as the raw body (`api/body.read_body`), not multipart as the
  bullet says: FastAPI parses form data before the auth dependency runs and spools it
  to disk, which is why every other upload is raw. The type is read from the first
  bytes. Members are unpacked in 1 MB chunks and the real bytes counted against a
  256 MB cap (a transaction takes about 620 bytes in a backup, measured on the seeded
  demo, so the cap holds about 400,000), whatever the archive declares; only stored
  and deflated members are read, `metadata.json` at most 64 kB, and the parsing runs
  in a thread. Every malformed file (not a ZIP, encrypted or bzip2/lzma members, a
  broken stream, bad or too deep JSON, rows with other columns, values that do not
  read, rows the database refuses) is a `ValidationError` with an `errors.data.*` key,
  and the restore rolls back. Tests remove each of these checks in turn and fail.
- The backup's download, restore, clear, seed and reset take a browser session only
  (`get_browser_user_id`): a bearer token is refused with 401. The download holds all of
  the family's data in plain form. Rates and the NBP fetch take either, like the
  other data routes. Who may do each is otherwise as before: any member of the family.
- The NBP throttle refuses with 409 `nbp_throttled` (no 429 error class exists) with
  `minutes` and `seconds`. The interval is taken before the fetch (`allow`) and given
  back when it fails (`SendThrottle.release`), so two requests at once fetch once. The fetch writes through the family's session, because
  `get_public_session` is barred from `api/v1` and `NbpRate` names `public` itself.
- Open question "an invalid or empty rate date": the request schema refuses it
  (default taken). Both sides one currency, a rate of a billion or more (the column is
  `NUMERIC(15, 6)`), one that rounds to 0, and one whose inverse rounds to 0 are
  refused too. More than six places are rounded half up, as the old field's
  `precision=6` did; the form reads `4,10` as 4.10. A rate and its inverse are one
  commit now. KAL-FXR-006 is new for the manual rate and its refusals.
- `GET /currency-rates?currency=` takes the member's currency as a query, like
  `/dashboard/money`; the rows carry `key` (`source:id`) and `deletable`.
- Account deletion stays on NiceGUI, under the Household tab, until wave B (the Data
  tab is the SPA's, and `/settings?tab=data` now redirects there). KAL-TEN-009's
  wording, its e2e test, `scripts/hosted_smoke.py`, `docs/privacy.md`,
  `docs/deployment.md` and the docstrings say Household.
- The backup's refusals now carry keys, which reverses the "backup migrates nothing"
  decision of `test_error_i18n_admin_infra.py` (made because NiceGUI showed `str(exc)`);
  KAL-ERR-009's wording follows.
- The ledger CSV answers `Cache-Control: no-store`, as the backup does.
- A restore keeps the security data (the owner's decision on the review's M2). It
  writes only `RESTORABLE_TABLES`, an allow-list in `backup_service`; `KEPT_TABLES`
  says why each other table is left alone (logins with their password hashes and
  session watermark, tokens, second factors, each member's own settings and channels,
  error events, problem reports), and a test holds every table of the metadata to one
  of the two. The file's rows for kept tables are ignored; a row naming a login the
  family does not have loses that reference, or is left out where it cannot be
  without one (a reminder's receipt), so a backup still moves between families.
- The download leaves the kept tables out as well. A file that can no longer restore
  them gains nothing from carrying password and token hashes and second-factor
  ciphertext, and a stolen file then holds no credential. KAL-SET-014 says so. Who may
  restore is unchanged: any member, from a browser session.
- Not here: `hide_parameters` for logged statements (a chores line).
- Downloads are plain links to the API (`download` attribute), so the browser keeps the
  server's file name; there is no blob URL, which the page's policy would block.
(filled in as work progresses)

### Lane L3 notes
- Log lines come from the server, never the page (inventory rule in
  `screens/shared.md`). The API's cookie dependency binds an opaque session
  reference (`session_log_ref`: an HMAC of the storage id, not the id the key
  ring uses), so the ring buffer keeps an SPA session's redacted lines and
  `POST /bug-reports` with `attach_logs` attaches them. The same reference is
  the report's `session_id`, the rate limit's key and what the Privacy tab
  shows as the session identifier (`GET /session/privacy`).
- `KALETA_BUG_REPORTS_ENABLED=false` refuses filing (403
  `bug_reports_disabled`) in `BugReportService.create`, so NiceGUI's dialog
  refuses too. Listing and withdrawing stay open: a member may always take
  their words back. The SPA dialog says reports are off instead of a form.
- The opt-out (`events_enabled`) was read only by NiceGUI's error capture. The
  API's error handlers now honour it as well, or the SPA's switch would do
  nothing for SPA errors.
- `event_retention_days` is dropped (open question default): the switch, its
  key, `get_event_retention_days` and the constant. Host and port are no longer
  on About; the debug report still lists the settings in force.
- "Trigger a test error" became `POST /instance/debug/test-error`, 404 unless
  `KALETA_DEBUG`, so the SPA's tray and report flow can be tried end to end.
- The SPA's shell dialog now files through the API; `web/src/shell/githubIssue.ts`
  is gone, the link is built on the server (`report_issue_url`).
  `views/bug_report_dialog.py` stays for NiceGUI's error tray, now on
  `BugReportService.submit`.
- KAL-BUG-005 is automated by an integration test of the webhook payload; the
  n8n flow's own part is a comment in the scenario now.
- `tests/e2e/test_settings_shell.py` (L1) used About as the unported tab; it now
  uses Security, which stays on NiceGUI until wave B.

## Implementation

Landed on 2027-01-01 (PR #605).

| SHA | Author | Date | Message |
|---|---|---|---|
| `a7416915` | Dawid Adamski | 2027-01-01 | Merge pull request #605 from DawidAdamski/plan/spa-identity-wave-a |

**Files changed:**
- SECURITY.md
- docs/architecture/screen-inventory.md
- docs/architecture/screens/identity.md
- docs/architecture/screens/import.md
- docs/bdd.md
- docs/deployment.md
- docs/plans/chores.md
- docs/plans/spa-identity-wave-a.md
- docs/privacy.md
- docs/tech-stack.md
- scripts/export_web.py
- scripts/hosted_smoke.py
- src/kaleta/api/__init__.py
- src/kaleta/api/deps.py
- src/kaleta/api/errors.py
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/audit.py
- src/kaleta/api/v1/backup.py
- src/kaleta/api/v1/bug_reports.py
- src/kaleta/api/v1/currency_rates.py
- src/kaleta/api/v1/data.py
- src/kaleta/api/v1/import_rules.py
- src/kaleta/api/v1/instance.py
- src/kaleta/api/v1/notifications.py
- src/kaleta/api/v1/payees.py
- src/kaleta/api/v1/privacy.py
- src/kaleta/api/v1/session.py
- src/kaleta/api/v1/transactions.py
- src/kaleta/auth/account_deletion.py
- src/kaleta/auth/login_rate_limit.py
- src/kaleta/auth/privacy_preferences.py
- src/kaleta/auth/report_quota.py
- src/kaleta/auth/session.py
- src/kaleta/auth/settings_preferences.py
- src/kaleta/db/audit.py
- src/kaleta/debug_info.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/logging_config.py
- src/kaleta/observability/__init__.py
- src/kaleta/observability/context.py
- src/kaleta/schemas/audit.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/bug_report.py
- src/kaleta/schemas/currency_rate.py
- src/kaleta/schemas/data.py
- src/kaleta/schemas/import_rule.py
- src/kaleta/schemas/instance.py
- src/kaleta/schemas/notification.py
- src/kaleta/schemas/payee_identity.py
- src/kaleta/schemas/settings_preferences.py
- src/kaleta/services/account_deletion_service.py
- src/kaleta/services/audit_service.py
- src/kaleta/services/backup_service.py
- src/kaleta/services/bug_report_delivery.py
- src/kaleta/services/bug_report_service.py
- src/kaleta/services/currency_rate_service.py
- src/kaleta/services/data_service.py
- src/kaleta/services/import_preferences.py
- src/kaleta/services/import_rule_service.py
- src/kaleta/services/instance_info_service.py
- src/kaleta/services/notification_service.py
- src/kaleta/services/payee_merge_service.py
- src/kaleta/services/planned_price_drift_service.py
- src/kaleta/spa.py
- src/kaleta/views/auto_post.py
- src/kaleta/views/bug_report_dialog.py
- src/kaleta/views/error_handling.py
- src/kaleta/views/settings/__init__.py
- src/kaleta/views/settings/about_tab.py
- src/kaleta/views/settings/appearance_tab.py
- src/kaleta/views/settings/constants.py
- src/kaleta/views/settings/data_tab.py
- src/kaleta/views/settings/delete_account_section.py
- src/kaleta/views/settings/example_data_section.py
- src/kaleta/views/settings/features_tab.py
- src/kaleta/views/settings/general_tab.py
- src/kaleta/views/settings/helpers.py
- src/kaleta/views/settings/history_tab.py
- src/kaleta/views/settings/import_tab.py
- src/kaleta/views/settings/notifications_tab.py
- src/kaleta/views/settings/page.py
- src/kaleta/views/settings/payee_automerge.py
- src/kaleta/views/settings/privacy_tab.py
- src/kaleta/views/settings/user_prefs.py
- tests/backup_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_bug_report.py
- tests/e2e/test_csv_import.py
- tests/e2e/test_dashboard_desktop.py
- tests/e2e/test_encryption_unlock.py
- tests/e2e/test_household.py
- tests/e2e/test_housekeeping.py
- tests/e2e/test_instance_admin.py
- tests/e2e/test_navigation.py
- tests/e2e/test_nbp_rates.py
- tests/e2e/test_notifications.py
- tests/e2e/test_page_shell.py
- tests/e2e/test_planned_transactions.py
- tests/e2e/test_settings_data_safety.py
- tests/e2e/test_settings_expansion.py
- tests/e2e/test_settings_history.py
- tests/e2e/test_settings_ledger_defaults.py
- tests/e2e/test_settings_seed_panel.py
- tests/e2e/test_settings_shell.py
- tests/e2e/test_settings_week_debug.py
- tests/e2e/test_spa_shell.py
- tests/e2e/test_tenant_signup.py
- tests/integration/test_api_about_privacy.py
- tests/integration/test_api_settings_history.py
- tests/integration/test_backup.py
- tests/integration/test_error_i18n_admin_infra.py
- tests/integration/test_notification_settings_api.py
- tests/integration/test_session_settings_preferences.py
- tests/integration/test_session_writes.py
- tests/integration/test_settings_data_api.py
- tests/integration/test_spa_shell.py
- tests/unit/auth/test_login_rate_limit.py
- tests/unit/services/test_backup_service.py
- tests/unit/services/test_bug_report_service.py
- tests/unit/services/test_transfer_pairing.py
- tests/unit/test_debug_info.py
- tests/unit/test_settings_preferences.py
- tests/unit/test_spa.py
- tests/unit/views/test_auto_post.py
- tests/unit/views/test_number_fields_round.py
- tests/unit/views/test_user_prefs.py
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/screens.ts
- web/src/screens/settings/AppearancePanel.vue
- web/src/screens/settings/FeaturesPanel.vue
- web/src/screens/settings/GeneralPanel.vue
- web/src/screens/settings/PayeeAutoMerge.vue
- web/src/screens/settings/PreferenceCard.vue
- web/src/screens/settings/SettingsScreen.vue
- web/src/screens/settings/about/AboutPanel.vue
- web/src/screens/settings/about/DebugCard.vue
- web/src/screens/settings/data/BackupCard.vue
- web/src/screens/settings/data/DataCard.vue
- web/src/screens/settings/data/DataPanel.vue
- web/src/screens/settings/data/ExampleDataCard.vue
- web/src/screens/settings/data/RateForm.vue
- web/src/screens/settings/data/RatesCard.vue
- web/src/screens/settings/history/HistoryPanel.vue
- web/src/screens/settings/history/HistoryRow.vue
- web/src/screens/settings/history/historyText.ts
- web/src/screens/settings/import/ImportPanel.vue
- web/src/screens/settings/import/ImportRuleForm.vue
- web/src/screens/settings/import/ImportRuleRow.vue
- web/src/screens/settings/import/columnSummary.ts
- web/src/screens/settings/notifications/FamilySchedule.vue
- web/src/screens/settings/notifications/MemberChannels.vue
- web/src/screens/settings/notifications/NotificationsPanel.vue
- web/src/screens/settings/notifications/notificationForm.ts
- web/src/screens/settings/panels.ts
- web/src/screens/settings/preferences.ts
- web/src/screens/settings/privacy/EncryptionCard.vue
- web/src/screens/settings/privacy/MyReports.vue
- web/src/screens/settings/privacy/PrivacyPanel.vue
- web/src/screens/settings/settingsTabs.ts
- web/src/shell/BugReportDialog.vue
- web/src/shell/githubIssue.ts
- web/src/stores/shell.ts
- web/tests/settings.test.ts
- web/tests/settingsHistory.test.ts
- web/tests/settingsPanels.test.ts
- web/tests/support.ts
- web/tests/texts.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
