# Screens: identity

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## `/settings` {#page-settings}

Settings, seven of its eleven tabs: personal preferences (General, Appearance, Features), saved import rules, change history with revert, install/debug information, and privacy with problem reports. ?tab=<name> opens a tab directly; an unknown name falls back to General. Data tab: exchange rates with an NBP fetch, backup export and restore, ledger CSV, clear all data, example data, and account deletion for the family's active owner. The deletion card shows on every instance, also a self-hosted one, while the view docstring and KAL-TEN-009 speak of hosted accounts only; the owner should decide which is right. On a local instance an administrator's login is kept, and their next sign-in starts a new, empty family. Notifications tab: the family's reminder schedule and the member's own channels. The listed payee auto-merge panel belongs to the Features tab (Housekeeping card). Household and Security tabs only (?tab=household, ?tab=security). Household: list members with key fingerprints, invite by link, approve, decline, remove, hand over ownership, rename yourself, leave. Security: data passphrase and recovery code, two-factor setup, recovery codes and turn-off, sign out everywhere, API bearer tokens.

Wave B (lane L1): the SPA serves `/settings/security` and `/settings/household` as empty panels for the other lanes to fill; `POST /session/step-up`, the step-up fields of `GET /auth/mfa` and `encryption` / `household_max_members` of `GET /session` are in the API.

Wave B (lane L4): the Household tab is the SPA's (`web/src/screens/settings/household/`) on `GET`/`POST`/`PUT`/`DELETE /household…`: the members with the actions allowed on each, invitations with the link returned once (`no-store`), approve through the secret guard, hand over behind `require_fresh_step_up`, rename yourself, leave. `household_tab.py` is deleted. Account deletion is unreachable until lane L5 ports it: its NiceGUI section is still rendered in the Household tab panel, but every `?tab=` now goes to the SPA.
Wave B (lane L2): two-factor setup, confirm, abandon, new recovery codes and turn-off moved to the SPA (`security/TwoFactorSection.vue`) over `/api/v1/auth/mfa/*`; the NiceGUI two-factor card is gone, and `security_tab.py` keeps only the step-up dialog the remaining cards use.
Wave B (lane L3): the Security panel's data passphrase (change, new recovery code, lock now), sign out everywhere and API tokens are SPA sections over `GET /session/keys`, `POST /session/passphrase`, `/session/recovery-code`, `/session/lock`, `/session/sign-out-everywhere` and `GET`/`POST`/`DELETE /auth/tokens`; `data_passphrase_card.py` and those cards of `security_tab.py` are gone.
Wave B (lane L5): account deletion is the Household panel's Danger zone (`household/DangerZoneCard.vue`) over `GET /account/deletion` and `POST /account/delete` (the passphrase through the secret guard; it shows on every instance, and KAL-TEN-009 now says so). `/settings` is the SPA's and opens General; `/settings?tab=<name>` keeps a 302 to `/settings/<name>` for good. `src/kaleta/views/settings/` is deleted: no Settings tab is NiceGUI's any more.

**Verdict:** port, size XL. It is linked from the sidebar and is the only screen for these preferences, import rules, history and own reports. Four controls inside it are candidates to drop or wire up, for the owner to decide: date_format, week_start, number_format and event_retention_days are saved but no code outside Settings uses them. The five listed files total 964 lines, both tabs are reachable, and I found no other page that offers backup, restore, clearing, seeding, rates, account deletion or reminder settings. The auto-merge panel should be ported with the Features tab, where it is rendered. The tabs total 1,431 lines (L), moved up one step for the chained security dialogs. The page is reachable by tab and by ?tab= links, and I found no other page offering these functions.

**View files**

- `src/kaleta/views/settings/page.py`
- `src/kaleta/views/settings/general_tab.py`
- `src/kaleta/views/settings/appearance_tab.py`
- `src/kaleta/views/settings/features_tab.py`
- `src/kaleta/views/settings/payee_automerge.py`
- `src/kaleta/views/settings/about_tab.py`
- `src/kaleta/views/settings/privacy_tab.py`
- `src/kaleta/views/settings/user_prefs.py`
- `src/kaleta/views/settings/helpers.py`
- `src/kaleta/views/settings/constants.py`
- `src/kaleta/views/bug_report_dialog.py`
- `src/kaleta/views/error_handling.py`
- `src/kaleta/views/settings/page.py (loads the data tab's currency context, lines 27-49)`
- `src/kaleta/views/settings/data_tab.py`
- `src/kaleta/views/settings/example_data_section.py`
- `src/kaleta/views/settings/delete_account_section.py`
- `src/kaleta/views/settings/payee_automerge.py (rendered by features_tab.py:91, not by the data tab)`
- `src/kaleta/views/settings/notifications_tab.py`
- `src/kaleta/views/settings/user_prefs.py (auto-merge getters)`
- `src/kaleta/views/settings/helpers.py (set_user_key)`
- `src/kaleta/views/accounts.py (COMMON_CURRENCIES only)`; since the port of `/accounts`, `OFFERED_CURRENCIES` in `src/kaleta/schemas/account.py`
- `src/kaleta/views/settings/household_tab.py (412 lines)`; deleted in wave B (lane L4)
- `src/kaleta/views/settings/security_tab.py (891 lines)`
- `src/kaleta/views/settings/page.py (108 lines, shared: opens a tab from ?tab=)`
- `src/kaleta/views/unlock.py (helpers passphrase_problem and recovery_code_panel, lines 60-111)`

**Service calls**

- read: `AccountService.list`, `ImportRuleService.list`, `MemberNameService.names`, `MemberNameService.is_household`, `BugReportService.list`, `bug_report_delivery.webhook_includes_logs (function)`, `CurrencyRateService.list_pairs`, `CurrencyRateService.build_relevant_pairs`, `CurrencyRateService.list_recent_for_pairs`, `nbp_fetch_throttle.retry_after_seconds (kaleta.auth.login_rate_limit, not a service)`, `BackupService.export`, `BackupService.export_filename`, `TransactionService.export_ledger_csv`, `TransactionService.ledger_csv_filename`, `DataService.seed_status`, `kaleta.auth.account_deletion.deletion_overview (function; wraps AccountDeletionService.is_owner and .members)`, `NotificationService.settings`, `NotificationService.preferences`, `NotificationService.preference_row`, `NotificationService.member_email`, `notification_service.custom_channels_allowed (function)`, `notification_service.operator_smtp (function)`, `HouseholdService.for_subject (via auth.household.with_household)`, `HouseholdService.members`, `HouseholdService.invitations`, `HouseholdService.is_owner`, `KeyService.has_recovery`, `MfaService.status`, `MfaService.reenrolment_required`, `MfaService.step_up_required`, `MfaService.is_enabled`, `HostedMfaService.is_enabled`, `ApiTokenService.list_tokens`
- write: `ImportRuleService.update`, `ImportRuleService.delete`, `PayeeMergeService.scan`, `AuditService.list_for_display`, `AuditService.revert`, `AuditService.clear`, `BugReportService.delete`, `BugReportService.create`, `bug_report_delivery.schedule_delivery (function)`, `event_capture.capture_exception_async (function)`, `CurrencyRateService.create_with_inverse`, `CurrencyRateService.delete`, `NbpRateService.import_latest`, `nbp_fetch_throttle.mark (kaleta.auth.login_rate_limit, not a service)`, `BackupService.restore`, `DataService.clear_all`, `DataService.seed_features`, `DataService.seed`, `kaleta.auth.account_deletion.delete_signed_in_account (function; wraps KeyService.open and AccountDeletionService.is_owner, .members, .delete)`, `kaleta.auth.session.finish_logout (function)`, `NotificationService.update_settings`, `NotificationService.update_preferences`, `HouseholdService.invite`, `HouseholdService.cancel_invitation`, `HouseholdService.approve (via auth.household.approve_member)`, `KeyService.unlock (via auth.household.approve_member)`, `HouseholdService.decline`, `HouseholdService.remove (via auth.household.remove_member)`, `HouseholdService.transfer_ownership`, `HouseholdService.set_display_name`, `HouseholdService.leave (via auth.household.leave_household)`, `KeyService.change_passphrase`, `KeyService.regenerate_recovery_code`, `MfaService.verify_challenge`, `MfaService.begin_enrolment`, `MfaService.confirm_enrolment`, `MfaService.abandon_enrolment`, `MfaService.regenerate_recovery_codes`, `MfaService.disable`, `HostedMfaService.prove`, `HostedMfaService.begin_hosted_enrolment`, `HostedMfaService.confirm_hosted_enrolment`, `HostedMfaService.abandon_hosted_enrolment`, `HostedMfaService.disable_hosted`, `AuthService.revoke_sessions`, `ApiTokenService.create_token`, `ApiTokenService.revoke_token`

**API gaps**

- `app.storage.user preferences (General, Appearance, Features, Privacy)`: No endpoint or schema reads or writes any preference; all 25 or so keys live only in the NiceGUI session store. spa-session-writes plans GET /api/v1/session with the preferences the shell needs, but no write and not the full set.
- `AuditService.history / revert / clear`, `MemberNameService.names`: closed in wave A (lane L2). `GET /audit` lists the entries with the member's name in a household; `POST /audit/{id}/revert` (404 unknown; 409 already reverted, not revertible, record gone, revert failed) and `DELETE /audit` take a browser session only. Only ledger tables are revertible (`REVERTIBLE_TABLES`).
- `PayeeMergeService.scan`: GET /payees/merges/proposals only covers the scan with auto-merge off. Nothing runs a scan with a threshold and returns the merged and remaining counts.
- `BugReportService.list`: No bug report router or schema. The page needs the signed-in member's own last 20 reports with report id, date, summary and status.
- `BugReportService.delete`: No endpoint to withdraw one's own report.
- `BugReportService.create`: No endpoint to file a report. It would also have to schedule webhook or e-mail delivery and attach the session's log lines on request, which the dialog does today.
- `debug_info.build_sections / sections_as_markdown`: No endpoint for the debug report. It must stay available only under KALETA_DEBUG and keep its masking on the server.
- `config settings (mode, debug, host, port, encryption_enabled)`: GET /health gives version and auth backend but not mode, debug, host, port or whether encryption is on, which the About and Privacy tabs show.
- `i18n.available_languages`: No endpoint lists the languages found in the locale files; an SPA that bundles the locales could supply this itself.
- `ImportRuleService.update / ImportRuleService.delete`: closed in wave A (lane L2); PUT and DELETE /import-rules/{id} take the cookie session with its CSRF token, and the SPA's Import panel uses them.
- `CurrencyRateService.list_pairs / build_relevant_pairs / list_recent_for_pairs`: No currency-rate router exists. One GET should return recent rates for the pairs relevant to the default currency; CurrencyRateResponse already exists with its source field.
- `CurrencyRateService.create_with_inverse`: No endpoint. CurrencyRateCreate exists but has no also_inverse field, and the service method returns None rather than the created rows.
- `CurrencyRateService.delete`: No endpoint. The method returns False for an unknown id, so a route must turn that into 404 and must not accept NBP row ids, which come from another table.
- `NbpRateService.import_latest`: No endpoint. It needs the public session and the instance-wide 15-minute throttle, with the remaining time in the refusal; NbpFetchResult can be the response.
- `BackupService.export`: No download endpoint for the backup ZIP. The response needs the filename from export_filename in Content-Disposition.
- `BackupService.restore`: No upload endpoint. It needs a multipart ZIP upload with the 100 MB limit enforced on the server and a response schema for the per-table row counts. The service opens the upload with zipfile.ZipFile before any check, so a file that is not a ZIP raises a plain exception, not the ValidationError its docstring promises. An endpoint would answer 500 unless the service converts it (`src/kaleta/services/backup_service.py:211`).
- `TransactionService.export_ledger_csv`: No CSV endpoint in the transactions router; its list route returns JSON only.
- `DataService.clear_all`: No endpoint, and no request schema carrying the typed DELETE confirmation.
- `DataService.seed_status`: No endpoint. The page also needs the ordered SEEDERS list (key, label_key, icon), which seed_status does not return beyond the key.
- `DataService.seed_features / DataService.seed`: No endpoints for additive seeding or for the wipe-and-reseed reset, and no schema for SeedOutcome. Unknown keys are silently ignored by the seeder.
- `deletion_overview / delete_signed_in_account`: No endpoint to read eligibility and members or to delete the account with a passphrase. Both read the tenant through session_tenant(), and the route must also end the session; the wrong-passphrase case needs its own error code. Every passphrase prompt needs an attempt limit and a refusal test.
- `PayeeMergeService.scan`: The payees router has GET /payees/merges/proposals and POST /payees/merges/proposals/dismiss, but no scan endpoint that merges at a threshold and returns merged and proposals.
- `NotificationService.settings / update_settings`: The notifications router only lists, marks read and dismisses. NotificationSettingsUpdate exists, but there is no GET or PUT route and no response schema.
- `NotificationService.preferences / preference_row / update_preferences`: No GET or PUT route. NotificationPreferenceUpdate exists; a response schema is missing and must report only that a webhook and SMTP password are set, never their values.
- `NotificationService.member_email / custom_channels_allowed / operator_smtp`: No endpoint gives the member's reminder address, whether custom channels are allowed, or whether a mail server is available; the tab needs all three to enable its controls.
- `app.storage.user payee_automerge_enabled, payee_automerge_threshold, currency, language`: No preferences endpoint exists under api/v1. These values live only in NiceGUI session storage, so the SPA cannot read or save them.
- `HouseholdService.members / is_owner / invitations`: No household router or schema exists in api/v1. The page needs one read with my member id, the owner flag, members (role, status, joined_at, fingerprint, has_keys) and, for the owner, open invitations.
- `HouseholdService.invite / cancel_invitation`: No endpoint. The create response must return the one-time link or token (no-store) and its expiry; cancel is keyed by e-mail because PendingInvitation carries no id.
- `HouseholdService.approve`: No endpoint. It must take the owner's passphrase and the fingerprint shown, and needs the browser session's key-ring entry (auth.household.approve_member), so a bearer token cannot stand in.
- `HouseholdService.decline / remove / transfer_ownership`: No endpoints. Remove needs the rekey flag, on by default as in the service, and may take long; transfer needs a server-side step-up check.
- `HouseholdService.set_display_name / leave`: No endpoints. Leave must also end the browser session and drop the member's cached watermark and key.
- `KeyService.has_recovery / change_passphrase / regenerate_recovery_code`: No endpoints or schemas for the data passphrase. The recovery code must be returned once with no-store.
- `auth.unlock.lock_this_session (Lock now)`: Not a service call: it drops the browser's key from the key ring. There is no endpoint to lock the current session.
- `MfaService.status`: GET /api/v1/auth/mfa exists but lacks reenrolment_required, whether a step-up is due now, and whether the factor is local or hosted, which decides if the dialogs ask for the password.
- `MfaService.begin_enrolment / confirm_enrolment / abandon_enrolment`: No endpoints; the auth router is documented as read-only. Needs QR and secret out, code in, one-time recovery codes out, and a cancel that drops the pending row.
- `HostedMfaService.begin_hosted_enrolment / confirm_hosted_enrolment / abandon_hosted_enrolment`: No endpoints. The HostedEnrolment object, which holds a provider access token, lives only in the open dialog's memory, so a stateless API needs a server-side holder for it between requests.
- `MfaService.verify_challenge / HostedMfaService.prove`: No step-up endpoint. It must check the code, count failures on mfa_rate_limiter and stamp mfa_verified_at in the session.
- `MfaService.regenerate_recovery_codes / disable, HostedMfaService.disable_hosted`: No endpoints. Each must also keep the acting session alive after the revocation watermark moves.
- `AuthService.revoke_sessions`: No sign-out-everywhere endpoint. It must include step-up, revocation cache, member-wide key lock and logout of the caller.
- `ApiTokenService.list_tokens / create_token / revoke_token`: No token endpoints or schemas. The raw value must appear only in the create response, and revoke should answer 404 for an unknown id (the service returns None).
- `all writes on both tabs`: Every write needs a role check and a refusal test. api/deps.py refuses state-changing requests made with a session cookie, so nothing here can be written from a browser until spa-session-writes lands. Most of these acts should then be cookie-only, since they depend on session state.
- `settings.household_max_members / encryption_enabled`: The tabs read both settings directly for the member limit text and to show the passphrase, fingerprint and re-key parts; no API route exposes them.

**Rules to move out of the view**

- Default value of every preference (for example 730 days for the subscription detector, 365 for duplicates, 30 overdue days, page size 50, auto-merge off, skip duplicates on). (`src/kaleta/views/settings/constants.py:12` → New preferences schema and service)
- Clamping and fallback when a preference is read: budget start day 1-28, pairing days 0-30, tolerance 0-100, dedupe distance 1-5, event retention 1-90 days with a fallback of 7, and only the offered page sizes, windows and groupings. (`src/kaleta/views/settings/user_prefs.py:57` → New preferences schema (validators))
- Ranges enforced only by the number widgets: detector and duplicate windows 30-1825 days, overdue lookback 1-180. A cleared field is stored as 0, which readers then treat as unset. (`src/kaleta/views/settings/features_tab.py:61` → New preferences schema (validators))
- Budget period for a date: before the configured start day, the date belongs to the previous calendar month. Used by the budgets page. (`src/kaleta/views/settings/user_prefs.py:77` → BudgetService or kaleta.core)
- The merge scan passes the threshold only when auto-merge is on; otherwise it scans without merging. (`src/kaleta/views/settings/payee_automerge.py:71` → PayeeMergeService, reading the stored preferences)
- Resetting Getting started is a two-key write: clear the dismissed mentor items and reopen onboarding. (`src/kaleta/views/settings/features_tab.py:38` → New preferences service (one reset operation))
- A stored default account that no longer exists is shown as none, but the stale id stays stored; choosing none removes the key. (`src/kaleta/views/settings/general_tab.py:174` → New preferences service)
- Done with `/accounts`: the list is `OFFERED_CURRENCIES` in `schemas/account.py`. It was a constant in the accounts view, not in any schema. (`src/kaleta/views/accounts.py:42` → schemas/account.py or kaleta.core)
- Reports are limited to the member's own, newest 20. Reading and deleting need an ownership check and a refusal test. (`src/kaleta/views/settings/privacy_tab.py:47` → BugReportService)
- Filing a report is several steps: attach log lines only if ticked, create it, then schedule delivery with logs only if the operator allows them. (`src/kaleta/views/bug_report_dialog.py:195` → BugReportService with bug_report_delivery)
- KALETA_BUG_REPORTS_ENABLED is read only by the retention scheduler. Neither the dialog nor BugReportService.create checks it, so a new endpoint should refuse a report when it is off. (`src/kaleta/services/bug_report_service.py:236` → BugReportService.create)
- The prefilled GitHub issue link carries only id, summary, version, route and event ids, never the description or the log lines. (`src/kaleta/views/bug_report_dialog.py:48` → BugReportService (return the URL))
- The debug panel is shown only when KALETA_DEBUG is on, session keys are listed by type only, and values are shown only for an allow-list of keys. (`src/kaleta/views/settings/about_tab.py:18` → debug_info module behind a debug-only endpoint)
- The relevant pairs are built from the member's default currency, the currencies of all accounts and the stored pairs; the foreign-currency list is every account currency other than the default. (`src/kaleta/views/settings/page.py:33` → CurrencyRateService (one method that takes the default currency))
- A manual rate always targets the default currency, and the form defaults to the first foreign currency and to storing the inverse. (`src/kaleta/views/settings/data_tab.py:141` → CurrencyRateService and an extended CurrencyRateCreate request schema)
- An invalid or empty rate date silently becomes today instead of being refused. (`src/kaleta/views/settings/data_tab.py:169` → CurrencyRateCreate (default or explicit refusal))
- Done with `/accounts` (`OFFERED_CURRENCIES`). The list of offered currencies was a constant in a view module. (`src/kaleta/views/accounts.py:42` → kaleta.core or a currency schema, served by the API)
- The manual NBP fetch is allowed once per 15 minutes per instance, marked only after success, and fails open when the limiter backend is down. (`src/kaleta/views/settings/data_tab.py:204` → NbpRateService or the new NBP fetch endpoint)
- Only the family's own rates may be deleted; NBP rows are read-only. (`src/kaleta/views/settings/data_tab.py:103` → CurrencyRateService.delete, keyed by source, or a deletable field in CurrencyRateResponse)
- Restore accepts a .zip of at most 100 MB. The server must enforce the size and type. (`src/kaleta/views/settings/data_tab.py:287` → BackupService.restore or the upload endpoint)
- Clearing all data requires the literal word DELETE. The server must check it, with a role check and a refusal test. (`src/kaleta/views/settings/data_tab.py:321` → A clear-data request schema)
- Before seeding, features that already hold rows are named as ones that will be skipped; afterwards the written total excludes skipped outcomes. (`src/kaleta/views/settings/example_data_section.py:58` → DataService seed status and seed result schemas)
- A successful account deletion must be followed by signing the browser out, which is a separate step in the view. (`src/kaleta/views/settings/delete_account_section.py:45` → The account deletion endpoint with kaleta.auth.account_deletion)
- The scan uses the stored threshold only when auto-merge is on; otherwise it passes None and only proposes. (`src/kaleta/views/settings/payee_automerge.py:71` → PayeeMergeService.scan or the scan endpoint, with server-side preferences)
- The stored auto-merge threshold falls back to 0.92 when unreadable, and is clamped to 0.80-0.99 and rounded to two places. PayeeMergeService.scan refuses a value outside that range instead of clamping it. (`src/kaleta/views/settings/user_prefs.py:124` → A member preferences schema)
- Four reminder kinds can be muted; the list is a constant in the view. (`src/kaleta/views/settings/notifications_tab.py:33` → NotificationService or schemas/notification.py)
- E-mail delivery counts as ready when the operator has SMTP, or custom channels are allowed and the member has SMTP. (`src/kaleta/views/settings/notifications_tab.py:105` → NotificationService, as a field of the preferences response)
- E-mail reminders are saved as off when the member has no address; update_preferences does not check this. (`src/kaleta/views/settings/notifications_tab.py:189` → NotificationService.update_preferences)
- If either quiet-hours end is empty or unparsable, both are cleared without a message. (`src/kaleta/views/settings/notifications_tab.py:186` → NotificationPreferenceUpdate validator)
- Blank webhook and SMTP password inputs mean keep the stored value, while other blank SMTP fields clear it; the port defaults to 587. (`src/kaleta/views/settings/notifications_tab.py:196` → NotificationPreferenceUpdate and NotificationService.update_preferences)
- One Save writes family settings and then member preferences, each with its own commit, so a refused webhook leaves the family part saved. (`src/kaleta/views/settings/notifications_tab.py:211` → NotificationService (one combined method) or two separately saved forms)
- Saving copies the interface language into the member's reminder locale. (`src/kaleta/views/settings/notifications_tab.py:194` → NotificationService with server-side member preferences)
- Handing over ownership needs a fresh two-factor code. The server must require this proof, with a refusal test. (`src/kaleta/views/settings/household_tab.py:225` → HouseholdService.transfer_ownership (accept mfa_verified_at))
- Sign out everywhere needs a fresh two-factor code. The server must require this proof, with a refusal test. (`src/kaleta/views/settings/security_tab.py:686` → An auth-layer sign-out-everywhere function wrapping AuthService.revoke_sessions)
- Sign out everywhere is a multi-step write: revoke sessions, forget the cached watermark, lock the member's keys everywhere, then log out. (`src/kaleta/views/settings/security_tab.py:689` → Same auth-layer function in kaleta.auth)
- Step-up orchestration: ask only if required, refuse if the factor vanished meanwhile, then stamp the session as verified. (`src/kaleta/views/settings/security_tab.py:106` → Auth-layer step-up function used by a step-up endpoint)
- Every prompt for a code, password or passphrase needs an attempt limit on the server: check the lock first, fail closed when the counter backend is down, clear on success. Key the counter by a reference that is unique across families, such as tenant_member_ref. (`src/kaleta/views/settings/security_tab.py:145 (also 299, 401, 567)` → One rate-limit guard in kaleta.auth used by every endpoint that takes a secret)
- Only a wrong credential counts as a failure. A stale factor (ConflictError), an unreadable secret (EncryptionError) or empty input does not spend one of the five tries. (`src/kaleta/views/settings/security_tab.py:176 (also 430, 580, 603)` → The same rate-limit guard)
- Cancelling a setup must abandon the enrolment, or a live secret (or an unverified provider factor) is left behind. (`src/kaleta/views/settings/security_tab.py:474` → MfaService / HostedMfaService: expire pending enrolments, since a closed browser tab will not call cancel)
- After confirming, reissuing codes or turning the factor off, the acting session is kept alive; confirming also counts as a fresh step-up. (`src/kaleta/views/settings/security_tab.py:488 (also 523, 650)` → Auth-layer wrappers around the MfaService writes)
- The backend is chosen by provider name, which decides whether step-up, setup and turn-off go to MfaService or HostedMfaService and need the login password. (`src/kaleta/views/settings/security_tab.py:84 (branches at 163, 320, 422, 591)` → A factory in services or auth, plus a flag in the MFA status schema)
- A new passphrase must match its confirmation and have at least 12 characters. The service enforces the length, but the view turns every service ValidationError into 'current passphrase is wrong'. (`src/kaleta/views/settings/data_passphrase_card.py:69 (mapping at 80; helper src/kaleta/views/unlock.py:60)` → Passphrase change schema, with distinct error codes from KeyService)
- Approve is offered only to the owner, for a pending member who has keys (or with encryption off); make-owner and remove only for active members other than yourself. The service enforces this, but TypeScript would repeat it. (`src/kaleta/views/settings/household_tab.py:133` → Household member response schema (allowed actions per member))
- The invitation link is built from public_url, or from the request's base URL when that is unset. (`src/kaleta/views/settings/household_tab.py:68` → Household API: return the finished link)
- Leaving is a multi-step write: leave with a re-key, forget the member's cached watermark and key, then end the session. (`src/kaleta/views/settings/household_tab.py:327` → kaleta.auth.household leave function, including the logout)

**Live behaviour**

- No timers. The merge scan runs inside the click handler with no progress shown; report delivery and error toasts run as background asyncio tasks. The error tray, event ids, log buffer and report rate limit are keyed by the NiceGUI websocket client id, and changes to language, currency, theme or weekly grouping reload the page. No timers or background tasks. NBP fetch (HTTP timeout 15 s), clearing and seeding run inside the click handler behind a spinner toast; restore only disables its button and then reloads the page. Refreshable tables and downloads go over the websocket. No timers or background tasks. Removing a member or leaving with encryption on rewrites all encrypted rows inside the request and freezes the household's keys meanwhile; the view only disables the button and waits (e2e allows 30 s). Passphrase work runs Argon2id. The step-up, setup and recovery dialogs hold server-side state over the websocket, notably the hosted enrolment.

**Browser state**

- language: read/write, UI language; reloads the page
- currency: read/write, default currency; reloads the page
- date_format: read/write, but nothing outside Settings reads it
- week_start: read/write, but nothing outside Settings reads it
- week_start_mode: read/write, weekly grouping in the ledger; reloads the page
- number_format: read/write, but its getter has no caller
- budget_month_start_day: read/write, first day of the budget month
- default_account_id: read/write/remove, account preselected in the add-transaction dialog
- dark_mode: read/write, theme; also written by the header toggle
- sidebar_mini: read/write, collapsed sidebar; also written by the header
- wizard_mentor_dismissed: reset to an empty list
- wizard_onboarding_open: set to true by the reset
- subscriptions_detector_days: read/write, subscription detector window
- housekeeping_duplicate_days: read/write, duplicate detector window
- payee_automerge_enabled: read/write, whether the scan merges on its own
- payee_automerge_threshold: read/write, confidence needed to merge
- payment_calendar_overdue_days: read/write, overdue lookback, also used by auto-post
- auto_post_due_on_startup: read/write, auto-post once per session
- transactions_upcoming_days: read/write, planned rows shown in the ledger (0, 7 or 30)
- transactions_page_size: read/write, ledger rows per page
- transactions_grouping: read/write, ledger grouping
- transfer_pairing_days: read/write, transfer matching window
- transfer_amount_tolerance: read/write, transfer matching tolerance, stored as text
- payee_dedupe_max_distance: read/write, similar-payee distance
- import_skip_duplicates_default: read/write, import default
- events_enabled: read/write, member's opt-out from error event capture
- event_retention_days: read/write, but the purge uses the instance setting instead
- SESSION_USER_ID (kaleta.auth.session): read, owner of the listed and deleted reports and the diagnostics label
- all keys: the About debug panel lists every key with its type
- currency: read in page.py; default currency for the rate table and the add-rate form
- language: read by the notifications tab and saved as the reminder locale
- SESSION_USER_ID constant from auth/session.py: read by the notifications tab to find the member; without it the member card is hidden and nothing can be saved
- payee_automerge_enabled: read and written by the auto-merge panel
- payee_automerge_threshold: read and written by the auto-merge panel
- tenant and session keys: read and cleared indirectly through session_tenant() and finish_logout() during account deletion
- user_id: read by both tabs to identify the member
- mfa_verified_at: read for step-up freshness, written after a correct code or a confirmed setup
- revalidated_at: written so this session survives its own revocation of the others
- authenticated, tenant_id, tenant_schema, auth_subject, email: read through session_tenant() for the household, the key service and the hosted e-mail
- rotate_nonce, rotate_at, rotate_purpose: written by finish_logout() after leaving or signing out everywhere (the session's login keys are cleared)
- currency: read by the shared settings page.py before any tab renders, not used by these two tabs
- Not app.storage.user: the session id in request.session keys the in-memory key ring used by Lock now, approve, remove and leave

**Scenarios:** KAL-SET-024, KAL-SET-025, KAL-SET-026, KAL-SET-027, KAL-SET-028, KAL-SET-029, KAL-SET-032, KAL-CSV-017, KAL-CSV-035, KAL-PID-014, KAL-PLN-018, KAL-HHS-015, KAL-ENC-008, KAL-BUG-001, KAL-BUG-002, KAL-BUG-004, KAL-BUG-005 (@manual), KAL-NAV-007, KAL-UIX-002, KAL-UIX-003, KAL-SET-013, KAL-SET-014, KAL-SET-015, KAL-SET-016, KAL-SET-020, KAL-SET-033, KAL-FXR-001, KAL-FXR-002, KAL-FXR-004, KAL-FXR-005, KAL-PLT-006, KAL-PLT-007, KAL-PLT-008, KAL-TEN-009, KAL-ENC-010, KAL-NTF-006, KAL-NTF-008, KAL-NTF-012, KAL-NTF-015, KAL-NTF-018, KAL-NTF-019, KAL-PID-010, KAL-PID-014 (@manual, Features tab), KAL-HHS-001, KAL-HHS-003, KAL-HHS-004, KAL-HHS-005, KAL-HHS-006, KAL-HHS-007, KAL-HHS-008, KAL-HHS-009, KAL-HHS-012, KAL-HHS-013, KAL-ENC-006, KAL-ENC-007, KAL-ENC-013, KAL-ENC-014, KAL-AUTH-013, KAL-AUTH-017, KAL-AUTH-019, KAL-AUTH-020, KAL-AUTH-029, KAL-AUTH-030, KAL-AUTH-035, KAL-AUTH-036, KAL-AUTH-038, KAL-AUTH-039, KAL-AUTH-040, KAL-ERR-006, KAL-ERR-007

**End-to-end tests:** `tests/e2e/test_settings_expansion.py`, `tests/e2e/test_settings_week_debug.py`, `tests/e2e/test_settings_ledger_defaults.py`, `tests/e2e/test_bug_report.py`, `tests/e2e/test_csv_import.py`, `tests/e2e/test_import_link_to_saved_mappings.py`, `tests/e2e/test_planned_transactions.py`, `tests/e2e/test_household.py`, `tests/e2e/test_encryption_unlock.py`, `tests/e2e/test_dashboard_desktop.py`, `tests/e2e/test_page_shell.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_settings_data_safety.py`, `tests/e2e/test_settings_seed_panel.py`, `tests/e2e/test_nbp_rates.py`, `tests/e2e/test_notifications.py`, `tests/e2e/test_tenant_signup.py`, `tests/e2e/test_mfa.py`, `tests/e2e/test_auth.py`

### `/settings/{tab}` {#page-settings-tab}

The SPA's Settings, ported in waves (plans `spa-identity-wave-a` and
`spa-identity-wave-b`). All eleven tabs stand in its bar, each the SPA's. A bare
`/settings` opens `/settings/general`; `/settings?tab=<name>` answers a 302 to
`/settings/<name>`, kept for links in old e-mails; an unknown name goes to
`/settings/general`. The tabs are `SETTINGS_TABS` in `src/kaleta/spa.py`, their
panels `web/src/screens/settings/panels.ts`.

- Moved to the SPA in wave A: General, Appearance, Features (with the payee
  auto-merge panel), Import, History, Notifications, Data, Privacy, About.
  Dropped: the date format, week start and number format controls, and the event
  retention field.
- Moved in wave B: Security, Household, and account deletion (now the Household
  panel's Danger zone).

## `/login` {#page-login}

Signs in by e-mail and password through the configured AuthProvider, and shows why the user was sent here (reason=...). It hands over to the code prompt, registration, password reset or magic link; on an empty self-hosted instance it redirects to /create-account.

**Verdict:** port, size M. It is the only password sign-in page and the target of every auth-guard redirect. login.py has 273 lines, but its rate-limit and hand-over logic, plus the shared 212-line auth_common.py, moves it up from S.

**View files**

- `src/kaleta/views/login.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/page_head.py`

**Service calls**

- read: `sign_in.registry_sign_up_state (LocalIdentityService.is_empty, LocalIdentityService.registration_mode)`, `LoginRateLimiter.is_locked / remaining_lock_seconds (login_rate_limiter, login_email_rate_limiter)`
- write: `AuthProvider.sign_in (local: LocalIdentityService.authenticate, TenantService.get_member_by_subject, MfaService.is_enabled; hosted: Supabase Auth)`, `SignInFlow.complete (TenantService.membership_for_sign_in, AuthService.record_login, MfaService.reenrolment_required, AuthProvider.sign_out)`, `sign_in.resend_confirmation (SendThrottle.allow, AuthProvider.resend_confirmation)`, `AuthProvider.request_magic_link`, `LoginRateLimiter.record_failure / clear (login_rate_limiter, login_email_rate_limiter)`

**API gaps**

- `AuthProvider.sign_in + SignInFlow.complete`: No sign-in endpoint exists: api/v1/auth.py has only GET /auth/mfa. Every route in v1_router also requires require_api_auth, so sign-in needs a separate unauthenticated router and a response that distinguishes signed-in, MFA-required and e-mail-not-verified; spa-session-writes puts signing in through the API out of scope.
- `sign_in.registry_sign_up_state`: No public endpoint reports first run, whether sign-up is open, or whether the provider sends mail (which controls the forgot-password and magic-link actions).
- `sign_in.resend_confirmation`: No endpoint. The answer must stay identical for sent, throttled and unknown addresses.
- `AuthProvider.request_magic_link`: No endpoint. The answer must not reveal whether the address has an account, and the endpoint needs a send limit per address.
- `LoginRateLimiter.remaining_lock_seconds`: The error envelope in api/errors.py carries only code, message and event_id, so there is no field or header for the seconds left, and no rate-limit or limiter-unavailable response for sign-in.
- `session.finish_login`: The login ends in a server-stamped nonce and GET /auth/session/rotate, which issues the new cookie. A JSON sign-in must rotate the session id itself or return that URL; no schema describes either.
- `auth.admin.stamp_login_flags`: A JSON sign-in that rotates the session itself must also call stamp_login_flags, and drop the session if that fails, as GET /auth/session/rotate does today. It sets the forced password change and the administrator navigation flag (`src/kaleta/auth/routes.py:50`).

**Rules to move out of the view**

- Check the IP lock and then the e-mail lock before trying the password, and refuse the sign-in when the limiter backend is unreachable (fail closed). (`src/kaleta/views/login.py:98` → SignInFlow or a new sign-in service in src/kaleta/auth/)
- Limiter keys: client host for one bucket, trimmed lower-cased e-mail for the other; the e-mail bucket is skipped when the field is empty. (`src/kaleta/views/login.py:50` → sign-in service in src/kaleta/auth/)
- A wrong password counts against both buckets and reports the longer remaining lock; an unconfirmed e-mail does not count as a failure. (`src/kaleta/views/login.py:131` → sign-in service in src/kaleta/auth/)
- The server decides when a right password resets the attempt counters. A limiter outage at that point must not block the sign-in. (`src/kaleta/views/login.py:166` → sign-in service in src/kaleta/auth/)
- Multi-step finish: MfaRequired parks a challenge and opens no session; otherwise complete the flow, use the re-enrolment target when one is owed, then rotate the session. (`src/kaleta/views/login.py:178` → SignInFlow, with a typed sign-in result schema in schemas/auth.py)
- First run redirects to /create-account, the sign-up link follows the registration mode, and mail actions appear only when the provider is Supabase. (`src/kaleta/views/login.py:77` → SignUpState, exposed as a public sign-in options schema)
- Resend and magic link require a non-empty e-mail address. (`src/kaleta/views/login.py:200` → request schema in schemas/auth.py)

**Live behaviour**

- No timers or background tasks. The submit, resend and magic-link handlers run over the websocket, which cannot set a cookie, so finish_login navigates to /auth/session/rotate with a nonce valid for 60 seconds.

**Browser state**

- authenticated: read to skip the page when already signed in
- language: read for translations and the page's lang attribute
- hosted_mfa_ref, hosted_mfa_at: written when a second factor is owed, cleared when a login finishes
- rotate_nonce, rotate_at, rotate_purpose, rotate_user_id, rotate_username, rotate_mfa_verified, rotate_tenant_id, rotate_tenant_schema, rotate_auth_subject, rotate_email: written by park_login for the rotation hop

**Scenarios:** KAL-AUTH-001, KAL-AUTH-002, KAL-AUTH-003, KAL-AUTH-008, KAL-AUTH-009, KAL-AUTH-011, KAL-AUTH-014, KAL-AUTH-021, KAL-AUTH-022, KAL-AUTH-025, KAL-AUTH-026, KAL-AUTH-027, KAL-AUTH-028, KAL-AUTH-029, KAL-AUTH-031, KAL-AUTH-034, KAL-AUTH-037, KAL-AUTH-041, KAL-AUTH-042, KAL-AUTH-043, KAL-AUTH-044, KAL-TEN-001, KAL-TEN-005, KAL-TEN-006, KAL-TEN-007, KAL-TEN-015, KAL-TEN-016, KAL-TEN-017, KAL-TEN-018, KAL-ADM-010, KAL-UIX-002, KAL-UIX-004

**End-to-end tests:** `tests/e2e/test_auth.py`, `tests/e2e/test_mfa.py`, `tests/e2e/test_tenant_signup.py`, `tests/e2e/test_self_hosted_first_run.py`, `tests/e2e/test_instance_admin.py`, `tests/e2e/test_household.py`, `tests/e2e/test_page_shell.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/conftest.py`

## `/login/mfa` {#page-login-mfa}

Second step of a sign-in: takes the authenticator code or a recovery code for a parked challenge and then finishes the login. It guards itself, because the session is not authenticated yet.

**Verdict:** port, size M. It is reachable from both the password and the magic-link sign-in, and nothing else accepts the login code. An SPA could show it as a step of the login screen, but its guards and rules are its own; 218 lines, moved up from S for the security logic.

**View files**

- `src/kaleta/views/login_mfa.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/page_head.py`

**Service calls**

- read: `LoginRateLimiter.is_locked / remaining_lock_seconds (mfa_rate_limiter)`
- write: `SignInFlow.verify_code (AuthProvider.mfa_challenge_verify, then SignInFlow.complete; local logins use MfaService.is_enabled and MfaService.verify_code)`, `SignInFlow.recover (local: MfaService.consume_recovery_code; hosted: HostedMfaService.recover; then SignInFlow.complete)`, `LoginRateLimiter.record_failure / clear (mfa_rate_limiter)`

**API gaps**

- `SignInFlow.verify_code`: No endpoint. GET /api/v1/auth/mfa only reports enrolment status for a user who is already signed in, and the router says enrolment and changes happen in the UI.
- `SignInFlow.recover`: No endpoint accepts a recovery code at sign-in.
- `session.hosted_mfa_pending`: No public endpoint says whether a challenge is pending, expired or absent, or whether the factor is local. The page needs that for its redirect and for the correct recovery-code warning.
- `LoginRateLimiter.remaining_lock_seconds`: The API error envelope has no field for the seconds left on a lock. Distinct codes are also needed for wrong code, factor removed, unreadable secret and limiter unavailable.
- `auth.admin.stamp_login_flags`: A JSON sign-in that rotates the session itself must also call stamp_login_flags, and drop the session if that fails, as GET /auth/session/rotate does today. It sets the forced password change and the administrator navigation flag (`src/kaleta/auth/routes.py:50`).

**Rules to move out of the view**

- The challenge must still be the same one at submit time; otherwise the user returns to the password step with mfa_expired, and with the original destination kept. (`src/kaleta/views/login_mfa.py:126` → SignInFlow (challenge check in src/kaleta/auth/))
- An expired challenge (explained, destination kept) is told apart from one that never existed (plain /login). (`src/kaleta/views/login_mfa.py:84` → challenge status schema in schemas/auth.py)
- Rate limit keyed by identity subject: check before verifying, fail closed when the backend is down, count wrong codes and wrong recovery codes, clear on success. (`src/kaleta/views/login_mfa.py:129` → SignInFlow)
- Only a wrong code counts as a failure: a removed factor (ConflictError), an unreadable secret (EncryptionError) and other errors do not use up a try. (`src/kaleta/views/login_mfa.py:148` → SignInFlow, with distinct error codes)
- A ConflictError drops the challenge and sends the user back to the password step with mfa_gone. (`src/kaleta/views/login_mfa.py:161` → SignInFlow)
- The warning before a recovery code is spent depends on the factor: with Supabase it turns two-factor off, for a local login the code is only crossed off. (`src/kaleta/views/login_mfa.py:108` → field on the challenge status schema in schemas/auth.py)
- An empty code is refused without counting as a failure. (`src/kaleta/views/login_mfa.py:142` → request schema in schemas/auth.py)
- Finish: clear the challenge, mark the session MFA-verified (which opens the step-up window), use the re-enrolment target when one is owed, then rotate the session. (`src/kaleta/views/login_mfa.py:193` → SignInFlow with the session helpers in src/kaleta/auth/)

**Live behaviour**

- No visible timer; the challenge expires after 10 minutes and is checked on load and on submit. Challenges live in one process's memory, so a restart loses them and replicas need sticky sessions; the submit runs over the websocket and ends in the /auth/session/rotate hop.

**Browser state**

- authenticated: read to skip the page when already signed in
- language: read for translations and the page's lang attribute
- hosted_mfa_ref: reference to the in-memory challenge; adopted from the ?c= parameter, read, and cleared when stale or finished
- hosted_mfa_at: start of the 10-minute window; written on adoption, read, cleared
- rotate_nonce, rotate_at, rotate_purpose, rotate_user_id, rotate_username, rotate_mfa_verified, rotate_tenant_id, rotate_tenant_schema, rotate_auth_subject, rotate_email: written by park_login for the rotation hop

**Scenarios:** KAL-AUTH-014, KAL-AUTH-015, KAL-AUTH-016, KAL-AUTH-021, KAL-AUTH-022, KAL-AUTH-023, KAL-AUTH-024, KAL-AUTH-026, KAL-AUTH-037, KAL-AUTH-038, KAL-AUTH-040, KAL-AUTH-041, KAL-AUTH-043, KAL-TEN-018

**End-to-end tests:** `tests/e2e/test_mfa.py`

## `/auth/magic` {#page-auth-magic}

Landing address of the e-mailed sign-in link on hosted (Supabase) instances. It draws nothing: it verifies token_hash, completes the sign-in or parks an MFA challenge, and redirects.

**Verdict:** port, size S. It is reachable in hosted mode and has e2e coverage, so the behaviour must stay. It renders no UI in 61 lines, so the port is a move to a server route rather than a Vue screen.

**View files**

- `src/kaleta/views/magic_link.py`

**Service calls**

- write: `AuthProvider.verify_magic_link`, `SignInFlow.complete (TenantService.membership_for_sign_in, AuthService.record_login, MfaService.reenrolment_required, AuthProvider.sign_out)`

**API gaps**

- `AuthProvider.verify_magic_link + SignInFlow.complete`: No route under /api/v1 does this, but none is needed if it becomes a plain FastAPI redirect route beside /auth/session/rotate in auth/routes.py. A JSON endpoint is needed only if the SPA itself handles the link.
- `auth.admin.stamp_login_flags`: A route that opens the session itself must also call stamp_login_flags, and drop the session if that fails, as GET /auth/session/rotate does today. It sets the forced password change and the administrator navigation flag (`src/kaleta/auth/routes.py:50`).

**Rules to move out of the view**

- The whole page is a multi-step write: verify the link, park a challenge if a factor is owed, else complete the sign-in and park the login for session rotation. (`src/kaleta/views/magic_link.py:27` → plain route in src/kaleta/auth/routes.py over SignInFlow)
- Error mapping: a missing or refused token gives link_expired; provider or provisioning failures give link_failed without saying which; an unverified e-mail gives a plain /login. (`src/kaleta/views/magic_link.py:31` → src/kaleta/auth/routes.py)
- The link is ignored (redirect to /) when the provider is not Supabase or the browser is already signed in. (`src/kaleta/views/magic_link.py:28` → src/kaleta/auth/routes.py)

**Live behaviour**

- none; it is one HTTP request that calls Supabase and redirects, with no websocket use.

**Browser state**

- authenticated: read to skip the link when already signed in
- hosted_mfa_ref, hosted_mfa_at: written when a second factor is owed, cleared when a login finishes
- rotate_nonce, rotate_at, rotate_purpose, rotate_user_id, rotate_username, rotate_mfa_verified, rotate_tenant_id, rotate_tenant_schema, rotate_auth_subject, rotate_email: written by park_login for the rotation hop

**Scenarios:** KAL-TEN-007, KAL-AUTH-037

**End-to-end tests:** `tests/e2e/test_tenant_signup.py`

## `/create-account` {#page-create-account}

Sign-up: creates the instance administrator on an empty local instance, a self-service login while registration is open, or a Supabase account that ends in "check your inbox" with a resend button. A sign-up that yields an identity is signed in at once and sent to /wizard.

**Verdict:** port, size S. It is the only way to create the first administrator in the browser and the only sign-up form; /login redirects an empty instance here and links here while sign-up is open.

**View files**

- `src/kaleta/views/create_account.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`

**Service calls**

- read: `LocalIdentityService.is_empty (via registry_sign_up_state, local only)`, `LocalIdentityService.registration_mode (via registry_sign_up_state, local only)`, `MfaService.reenrolment_required (via SignInFlow.complete)`
- write: `AuthProvider.sign_up (RegistryAuthProvider -> LocalIdentityService.sign_up; SupabaseAuthProvider -> GoTrue /signup)`, `TenantService.membership_for_sign_in (via SignInFlow.complete; provisions the family on first sign-in)`, `AuthService.record_login (via SignInFlow.complete)`, `AuthProvider.sign_out (via SignInFlow.complete; no-op for local)`, `AuthProvider.resend_confirmation (via sign_in.resend_confirmation, throttled to one per minute per address)`

**API gaps**

- `sign_in.registry_sign_up_state`: No endpoint returns first_run/open, the provider name or whether encryption is on. The page needs them before anyone signs in, but v1_router puts require_api_auth on every route (src/kaleta/api/v1/__init__.py).
- `AuthProvider.sign_up + SignInFlow.complete`: No sign-up endpoint and no request/response schema; api/v1/auth.py has only GET /auth/mfa. It must be public, protected against CSRF, and return either "signed in" or "check inbox".
- `session.finish_login`: No API way to open a cookie session. Today the handler parks the user in app.storage.user and navigates to /auth/session/rotate, which issues the new session id; the endpoint must rotate the id in its own response.
- `auth.admin.stamp_login_flags`: A sign-up endpoint that opens the session itself must also call stamp_login_flags, and drop the session if that fails, as GET /auth/session/rotate does today. It sets the forced password change and the administrator navigation flag (`src/kaleta/auth/routes.py:50`).
- `sign_in.resend_confirmation`: No resend endpoint. It must be public and answer the same whether the mail was sent, throttled or the address is unknown.

**Rules to move out of the view**

- A new password has a minimum and a maximum length. The server must enforce both for every provider, with a refusal test. (`src/kaleta/views/create_account.py:64` → New SignUpRequest schema in schemas/auth.py, sharing LocalIdentityService's MIN/MAX_PASSWORD_LENGTH)
- With Supabase, the e-mail must not be empty; the provider class only trims it. For local logins the service already normalises the address and refuses an empty or malformed one. (`src/kaleta/views/create_account.py:57` → SignUpRequest schema)
- Eligibility: a signed-in browser goes to /, and a closed registration goes to /login. LocalIdentityService.sign_up also refuses, so the page only needs the state. (`src/kaleta/views/create_account.py:36` → Public sign-up state endpoint backed by registry_sign_up_state)
- Multi-step write: sign up, then branch on result.identity (None means check inbox), then complete the sign-in, provision the family and open the session with target /wizard. (`src/kaleta/views/create_account.py:72` → One server-side sign-up call in auth/sign_in.py that returns the outcome and the next path)
- Copy variants depend on server facts: first run, local provider (sends no mail) and encryption on (passphrase step announced). (`src/kaleta/views/create_account.py:46` → Fields in the sign-up state response schema)

**Live behaviour**

- No timers or background tasks. Submit and resend run over the websocket, and the check-inbox state replaces the form in place without a URL, so a reload loses it.

**Browser state**

- authenticated: read, redirects a signed-in browser to /
- language: read by t() and the page head
- rotate_nonce, rotate_at, rotate_purpose, rotate_user_id, rotate_username, rotate_mfa_verified, rotate_tenant_id, rotate_tenant_schema, rotate_auth_subject, rotate_email: written by finish_login and consumed by /auth/session/rotate
- hosted_mfa_ref, hosted_mfa_at: cleared by finish_login

**Scenarios:** KAL-TEN-001, KAL-TEN-006, KAL-TEN-015, KAL-TEN-016, KAL-AUTH-043, KAL-ADM-010, KAL-HHS-011

**End-to-end tests:** `tests/e2e/test_self_hosted_first_run.py`, `tests/e2e/test_tenant_signup.py`, `tests/e2e/test_household.py`, `tests/e2e/test_instance_admin.py`

## `/join` {#page-join}

Landing page of a household invitation link (?token=...). With local logins the invitee chooses a password, is signed in and sent to /unlock; with Supabase it shows the invited address and links to sign-up and sign-in; a dead link says so.

**Verdict:** port, size S. HouseholdService builds invitation links to /join?token=..., and it is the only place a local invitee can create a login. It shares the password form with /create-account but has a different proof (token) and target.

**View files**

- `src/kaleta/views/join.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`

**Service calls**

- read: `HouseholdInvitations.preview (via auth.household.preview_invitation)`, `AuthProvider.sign_in (RegistryAuthProvider -> LocalIdentityService.authenticate, TenantService.get_member_by_subject, MfaService when a factor exists)`, `MfaService.reenrolment_required (via SignInFlow.complete)`
- write: `HouseholdInvitations.accept_with_password (via auth.household.accept_invitation)`, `TenantService.membership_for_sign_in (via SignInFlow.complete)`, `AuthService.record_login (via SignInFlow.complete)`, `AuthProvider.sign_out (via SignInFlow.complete; no-op for local)`

**API gaps**

- `HouseholdInvitations.preview`: No household or invitation router exists in api/v1. The page needs a public endpoint that takes the token and returns the e-mail and the provider name, with one answer for used, replaced, expired and unknown links.
- `HouseholdInvitations.accept_with_password`: No public accept endpoint and no schema for token + password. It should accept, sign in and open the session in one request.
- `SignInFlow.complete + session.finish_login`: No API way to sign in or open and rotate a cookie session; api/v1/auth.py has only GET /auth/mfa.
- `auth.admin.stamp_login_flags`: A join endpoint that opens the session itself must also call stamp_login_flags, and drop the session if that fails, as GET /auth/session/rotate does today. It sets the forced password change and the administrator navigation flag (`src/kaleta/auth/routes.py:50`).

**Rules to move out of the view**

- Multi-step write: accept the invitation, sign in with the new login, complete the sign-in, open the session, go to /unlock. (`src/kaleta/views/join.py:78` → One server-side join call in auth/household.py or auth/sign_in.py)
- Partial failure: once accepted, the invitation is spent, so a later error must say the login exists and point to the login page; a result that needs a second factor goes to /login. (`src/kaleta/views/join.py:84` → Join response outcome (joined / sign in instead), decided in the auth layer)
- Only local logins choose a password here; with any other provider the invitee signs up or signs in with the invited address. (`src/kaleta/views/join.py:58` → Field in the invitation preview response schema)

**Live behaviour**

- No timers or background tasks. Submit runs over the websocket and disables the button while the invitation is being accepted.

**Browser state**

- authenticated: read, redirects a signed-in browser to /
- language: read by t() and the page head
- rotate_nonce, rotate_at, rotate_purpose, rotate_user_id, rotate_username, rotate_mfa_verified, rotate_tenant_id, rotate_tenant_schema, rotate_auth_subject, rotate_email: written by finish_login and consumed by /auth/session/rotate
- hosted_mfa_ref, hosted_mfa_at: cleared by finish_login

**Scenarios:** KAL-HHS-001, KAL-HHS-002, KAL-HHS-011, KAL-HHS-013, KAL-HHS-014, KAL-AUTH-043

**End-to-end tests:** `tests/e2e/test_household.py`

## `/reset-password` {#page-reset-password}

Forgotten password on a Supabase instance: without a token it asks for the e-mail and has a link sent; with ?token_hash=... it sets the new password. With local logins, or when signed in, it redirects to /login.

**Verdict:** port, size S. Linked from /login as "Forgot password?" and the target of the provider's recovery e-mail. It is unreachable on local instances by design, but required on hosted ones.

**View files**

- `src/kaleta/views/reset_password.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`

**Service calls**

- write: `AuthProvider.request_password_reset (SupabaseAuthProvider -> GoTrue /recover)`, `AuthProvider.confirm_password_reset (SupabaseAuthProvider -> GoTrue /verify, then PUT /user, then sign_out)`

**API gaps**

- `AuthProvider.request_password_reset`: No endpoint. It must be public and keep one answer for known, unknown and rate-limited addresses, and it needs a send limit per address.
- `AuthProvider.confirm_password_reset`: No endpoint and no schema for token_hash + new password. It must be public and protected against CSRF.
- `get_auth_provider().name`: No endpoint tells an anonymous client which provider is in use, which decides whether this page exists at all; the sign-up state endpoint could carry it.

**Rules to move out of the view**

- A new password has a minimum length. The server must enforce it for every provider, with a refusal test. (`src/kaleta/views/reset_password.py:74` → New PasswordResetConfirm schema in schemas/auth.py)
- The e-mail is trimmed and must not be empty. (`src/kaleta/views/reset_password.py:48` → New PasswordResetRequest schema in schemas/auth.py)
- The page is available only with the Supabase provider and when signed out. (`src/kaleta/views/reset_password.py:35` → Capability flag in the public auth state response; RegistryAuthProvider already refuses both calls)

**Live behaviour**

- none

**Browser state**

- authenticated: read, redirects a signed-in browser to /login
- language: read by t() and the page head

**Scenarios:** KAL-TEN-005, KAL-AUTH-043

**End-to-end tests:** `tests/e2e/test_tenant_signup.py`

## `/change-password` {#page-change-password}

Forced step after signing in with a password an administrator set: the member chooses their own before any other page opens, or logs out. It is not a general change-password form; without the flag it redirects to /.

**Verdict:** port, size S. The page guard redirects every page here while the flag is set, so it is reachable and required for passwords created or reset by an administrator. No other page in this group performs the forced change.

**View files**

- `src/kaleta/views/change_password.py`
- `src/kaleta/views/auth_common.py`
- `src/kaleta/views/components/submit_form.py`

**Service calls**

- read: `LocalIdentityService.verify_password (via auth.admin.change_own_password; refuses reusing the given password)`
- write: `LocalIdentityService.set_password (via auth.admin.change_own_password)`, `AuthService.revoke_sessions (via auth.admin.change_own_password)`

**API gaps**

- `auth.admin.change_own_password`: No endpoint and no schema. It must accept a cookie session whose password is pending, which get_current_user_id refuses today with 401 (src/kaleta/api/deps.py, _password_pending), and cookie writes are refused altogether.
- `auth.admin.must_change_password`: No session endpoint exposes the pending flag or the username. The API answers only a generic 401, so an SPA cannot tell "change your password" from "signed out".
- `session.finish_logout`: No logout endpoint. Logout runs in a websocket handler and then goes through /auth/session/rotate.

**Rules to move out of the view**

- The page opens only for a signed-in session that carries the forced-change flag. The page middleware sends every other page here first, ahead of the passphrase prompt. (`src/kaleta/views/change_password.py:37` → Session state response (next required step) from the auth layer; the API guard keeps enforcing it)

**Live behaviour**

- No timers or background tasks. Submit and logout run over the websocket; a successful change signs out the member's other browsers.

**Browser state**

- authenticated: read, redirects to /login when missing
- set_by_admin: read as the forced-change flag, removed after the change
- username: read for the hidden password-manager hint
- user_id, tenant_id, tenant_schema, auth_subject, email: read by change_own_password
- revalidated_at: written so this browser survives the session revocation
- language: read by t() and the page head
- rotate_nonce, rotate_at, rotate_purpose: written on logout; logout also clears the session keys

**Scenarios:** KAL-ADM-009, KAL-AUTH-043

**End-to-end tests:** `tests/e2e/test_instance_admin.py`

## `/unlock` {#page-unlock}

The gate between signed in and able to read the data. It renders one of four states: set up a data passphrase (ending on a one-time recovery code), wait for the owner's approval, household being re-keyed, or unlock with the passphrase or recovery code (non-owners may also reset their keys).

**Verdict:** port, size M. Every member passes through it after each sign-in and after a server restart, and the page guard sends locked sessions here. No other page covers it; Settings only changes the passphrase of an already unlocked session.

**View files**

- `src/kaleta/views/unlock.py`
- `src/kaleta/views/auth_common.py`

**Service calls**

- read: `KeyService.status`, `HouseholdService.is_owner`, `HouseholdService.waiting_room`, `LocalIdentityService.verify_password`
- write: `KeyService.setup`, `KeyService.unlock`, `KeyService.recover`, `HouseholdService.reset_keys`

**API gaps**

- `KeyService.status`: No key or unlock router exists in api/v1. The SPA needs one read returning the state (setup_required, awaiting_key, rekeying, ready, already unlocked, encryption off), may_reset and the minimum passphrase length.
- `KeyService.setup`: No endpoint. It must run the login-password check on the server, return the recovery code once and answer 409 when a passphrase is already set up.
- `KeyService.unlock`: No endpoint. It must apply the member and address rate limits and return the wait in seconds; today a locked session only gets 423 from api/deps.py.
- `KeyService.recover`: No endpoint. It needs the same rate limits as unlock and must return the replacement recovery code once.
- `HouseholdService.waiting_room`: No household router exists. The page needs the owner's e-mail and the member's own key fingerprint while the session is still locked.
- `HouseholdService.reset_keys`: No endpoint; it is a write made from a locked session.
- `api.deps.get_current_user_id (auth dependency)`: The shared dependency answers 423 to a locked cookie session and refuses cookie writes, so all of these routes need a dependency that accepts signed-in but locked sessions. The cookie-write half is planned in spa-session-writes.
- `auth.key_share.unlock_destination / GET /auth/unlock/bind`: The key-share cookie is set by a separate navigation with a nonce because a websocket cannot set cookies. A plain HTTP unlock endpoint could bind the key and set the cookie in its own response; setup and recover need the same.
- `auth.session.finish_logout`: No sign-out endpoint in api/v1; the page needs one that works from a locked session.

**Rules to move out of the view**

- The page state is chosen in a fixed order: household re-keying first, then setup_required, awaiting_key, otherwise unlock. (`src/kaleta/views/unlock.py:118` → KeyService (one status result that includes re-keying) and a new key-status schema)
- Resetting the keys is offered only to a member who is not the owner. reset_keys already refuses the owner, so only the eligibility flag is missing. (`src/kaleta/views/unlock.py:137` → may_reset field on the key-status schema)
- A new passphrase must not equal a local login's password. The server must check this wherever a passphrase is chosen, with a refusal test. (`src/kaleta/views/unlock.py:189` → KeyService.setup and KeyService.recover (or the auth helper that wraps them))
- Unlock and recovery are rate limited: check the wait before trying, count a wrong attempt, clear the member's count on success, and refuse all attempts when the counter store is unreachable. (`src/kaleta/views/unlock.py:229` → auth/unlock.py as one guarded unlock and recover operation used by the endpoint)
- Minimum length (12) and matching confirmation are checked in the view with its own messages. The service enforces the length; no schema carries it, and the settings passphrase card reuses this helper. (`src/kaleta/views/unlock.py:65` → new passphrase request schema (min_length); the confirmation match stays in the client)
- A conflict during set-up or unlock (set up in another tab, approved, re-keyed or frozen meanwhile) means reload the state, not show an error. (`src/kaleta/views/unlock.py:202` → documented 409 codes on the key endpoints)
- The redirect_to target is made safe on the server before use, against open redirects. (`src/kaleta/views/unlock.py:109` → auth/redirects.safe_redirect stays on the server; the SPA router needs an equivalent same-origin check)

**Live behaviour**

- No timers: the waiting and re-keying states refresh only when the user presses Try again. Set-up can be slow because it runs Argon2id (at most 4 derivations at once per process) and, for the first member, encrypts all existing data. All forms submit over the websocket.

**Browser state**

- authenticated: read to require a sign-in
- user_id: read to find the member's key block and rate-limit reference
- tenant_id, tenant_schema, auth_subject, email: read to resolve the family and the login
- unlock_bind_nonce: written before navigating to /auth/unlock/bind when unlocks are shared through Valkey
- unlock_bind_at: written with the nonce, for its 60-second lifetime
- rotate_nonce, rotate_at, rotate_purpose: written by Sign out, which also clears the session keys

**Scenarios:** KAL-ENC-002, KAL-ENC-003, KAL-ENC-004, KAL-ENC-005, KAL-ENC-007, KAL-ENC-012, KAL-ENC-014, KAL-ENC-015, KAL-ENC-016, KAL-TEN-012, KAL-TEN-013, KAL-TEN-020, KAL-HHS-002, KAL-HHS-003, KAL-HHS-010, KAL-HHS-013

**End-to-end tests:** `tests/e2e/test_encryption_unlock.py`, `tests/e2e/test_household.py`, `tests/e2e/test_tenant_signup.py`, `tests/e2e/test_self_hosted_first_run.py`, `tests/e2e/test_instance_admin.py`

## `/admin` {#page-admin}

The instance administrator's panel: instance facts, registration mode, families (create, suspend, resume, delete), local logins (reset password, sign out, disable, promote) and the audit trail. Anyone else gets a 404.

**Verdict:** port, size M. It is the only interface for these tasks besides the kaleta-admin command, it is linked in administrators' navigation, and eleven scenarios cover its area. No other page duplicates it.

**View files**

- `src/kaleta/views/admin.py`

**Service calls**

- read: `InstanceAdminService.for_actor (on every call)`, `InstanceAdminService.info`, `InstanceAdminService.families`, `InstanceAdminService.logins`, `InstanceAdminService.audit_trail`, `MfaService.is_enabled`, `HostedMfaService.is_enabled`, `LocalIdentityService.verify_password`
- write: `InstanceAdminService.set_registration_mode`, `InstanceAdminService.create_family`, `InstanceAdminService.suspend`, `InstanceAdminService.resume`, `InstanceAdminService.delete`, `InstanceAdminService.reset_password`, `InstanceAdminService.revoke_sessions`, `InstanceAdminService.set_disabled`, `InstanceAdminService.set_admin`, `MfaService.verify_challenge`, `HostedMfaService.prove`, `AuthProvider.sign_in and sign_out (Supabase without a second factor, to prove the password)`

**API gaps**

- `InstanceAdminService.info`: No admin router exists. GET /health gives an administrator the version, auth backend and suspended family ids, but not the family count, login count or registration mode. The response also needs a capability flag for logins and family creation: the service refuses both when the backend is not local, and the client must know not to offer them.
- `InstanceAdminService.families`: No endpoint and no Pydantic schema; FamilyRow is a dataclass in the service. The service returns every family without paging.
- `InstanceAdminService.logins`: No endpoint or schema for LoginRow, and no paging. It raises on a Supabase instance, so the response must be able to say logins are not available.
- `InstanceAdminService.audit_trail`: No endpoint or schema. The service returns the newest 50 rows with no paging, and actors as subjects such as local:3 rather than e-mail addresses.
- `InstanceAdminService.set_registration_mode`: No endpoint.
- `InstanceAdminService.create_family`: No endpoint. The response must carry the owner's one-time password exactly once.
- `InstanceAdminService.suspend / resume / delete`: No endpoints. Delete must require the typed label, because typed=None is reserved for the command line.
- `InstanceAdminService.reset_password`: No endpoint. The response must carry the one-time password exactly once.
- `InstanceAdminService.revoke_sessions / set_disabled / set_admin`: No endpoints. Disabling must go through set_login_disabled_as_admin so that the member's cached watermark and key are dropped too.
- `auth.admin.prove_admin / admin_step_up_needed / admin_needs_code`: No step-up endpoint. The API needs a route that proves password and code, plus an error code for step-up required that says whether a code is needed. A limiter outage needs its own error code too: prove_admin does not catch it and the dialog catches only KaletaError, so today the action is refused without a message (`src/kaleta/auth/admin.py:165`, `src/kaleta/views/admin.py:406`).
- `api.deps (administrator dependency)`: Only health.py checks for an instance administrator. Admin routes need a dependency built on InstanceAdminService.for_actor that answers 404 to everyone else and defines whether a bearer token may be used at all.

**Rules to move out of the view**

- Every action requires the administrator's password, and a code with two-factor on, proved within the last 15 minutes. Every admin write needs this check on the server and a refusal test. (`src/kaleta/views/admin.py:160` → auth/admin.py, enforced on the server by the dependency of every admin write route)
- A family is shown as pending when its owner has never signed in and its status is active. (`src/kaleta/views/admin.py:225` → InstanceAdminService.families: a display status on the family response schema)
- Audit actors are resolved from local:<id> to an e-mail address using the login list, and an empty actor means the kaleta-admin command. (`src/kaleta/views/admin.py:76` → InstanceAdminService.audit_trail with an audit response schema)
- Suspend is available only for an active family; other statuses offer resume (when suspended) or delete alone. TenantService.resume already refuses a family that is not suspended, but TenantService.suspend accepts any status, so a family that is being provisioned, re-keyed or deleted could be marked suspended. (`src/kaleta/views/admin.py:243` → active-only check in TenantService.suspend, plus allowed actions on the family response schema)
- The audit detail is treated as a registration mode when its text matches one. (`src/kaleta/views/admin.py:102` → typed detail field on the audit response schema)

**Live behaviour**

- No timers or background tasks. Creating a family provisions and migrates a schema and deleting one drops it inside the request, so both can take noticeable time; after each action the page reloads all four data sets.

**Browser state**

- authenticated, tenant_id, tenant_schema, auth_subject, email: read to find who is asking
- user_id: read for the second-factor check and the step-up rate-limit key
- admin_step_up_at: read before each action and written after the password is proved
- instance_admin: read by the shared layout to show the navigation entry, not by the page itself

**Scenarios:** KAL-ADM-001, KAL-ADM-002, KAL-ADM-003, KAL-ADM-004, KAL-ADM-005, KAL-ADM-006, KAL-ADM-007, KAL-ADM-008, KAL-ADM-009, KAL-ADM-010, KAL-ADM-011

**End-to-end tests:** `tests/e2e/test_instance_admin.py`
