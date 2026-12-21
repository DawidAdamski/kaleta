# Screens: shared

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## The shell {#shell}

The frame of every signed-in page: header, drawer, phone tab bar, Ctrl/Cmd+K palette, shortcut help, notification bell, account menu with logout, demo banner, error tray, bug report dialog and the session-start auto-post. It also supplies the page head, the theme and shared components (icon button, form, reservoir, amount tone, empty states, chart colours).

**Verdict:** port, size XL. 45 view files call page_layout, so every ported screen needs this shell first. The 16 listed files are about 4,700 lines, of which theme.py is 2,415 lines of mostly CSS and class names that spa-foundation plans to export rather than rewrite.

**View files**

- `src/kaleta/views/layout.py`
- `src/kaleta/views/page_head.py`
- `src/kaleta/views/auto_post.py`
- `src/kaleta/views/bug_report_dialog.py`
- `src/kaleta/views/error_handling.py`
- `src/kaleta/views/theme.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/notification_bell.py`
- `src/kaleta/views/components/icon_button.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/components/keep_focus.py`
- `src/kaleta/views/components/reservoir.py`
- `src/kaleta/views/components/amount_label.py`
- `src/kaleta/views/components/empty_state.py`
- `src/kaleta/views/settings/user_prefs.py`
- `src/kaleta/views/settings/constants.py`

**Service calls**

- read: `NotificationService.list_for_member`, `TransactionService.format_signed_amount`, `TransactionService.format_net`, `bug_report_service.webhook_payload (module function)`, `bug_report_delivery.webhook_includes_logs (module function)`
- write: `NotificationService.mark_read`, `NotificationService.dismiss`, `NotificationService.mark_all_read`, `PlannedTransactionService.post_due`, `BugReportService.create`, `AuthService.record_logout`, `bug_report_delivery.schedule_delivery (module function)`, `event_capture.capture_exception_async (module function)`

**API gaps**

- `NotificationService.mark_all_read`: api/v1/notifications.py has list, /{id}/read and /{id}/dismiss, but no mark-all-read route.
- `NotificationService.mark_read / NotificationService.dismiss`: Both routes exist, but get_current_user_id in api/deps.py refuses a cookie session for any unsafe method, so a browser cannot use them until spa-session-writes lands.
- `PlannedTransactionService.post_due`: api/v1/planned.py has no route that posts due occurrences, only CRUD, toggle-active, occurrences and skip/unskip. The session-start run has nothing to call.
- `BugReportService.create`: No bug report router or schema exists. The endpoint must also attach the server-side log buffer when asked, set session and user ids itself, and schedule the webhook/e-mail delivery.
- `AuthService.record_logout`: api/v1/auth.py only has GET /auth/mfa. Logout needs a route that records the audit event, clears the session, drops the data key and rotates the session id, which finish_logout does today through ui.navigate.
- `Session bootstrap (app.storage.user, session_is_admin, settings.demo, settings.api_docs_enabled, app_version)`: No route returns the username, language, dark mode, sidebar state, admin hint, demo flag or docs flag. /api/v1/health gives a signed-in caller the version, the sign-in backend and whether migrations are pending, but none of these. The GET /api/v1/session planned in spa-session-writes should also carry the admin, demo and docs flags.
- `User preferences (dark_mode, sidebar_mini, nav_collapsed, demo_banner_dismissed)`: No API reads or writes the preferences kept in app.storage.user, so the shell's toggles cannot be saved from an SPA.
- `event_capture.capture_exception_async`: The API error handler captures 5xx errors and returns event_id, but it never consults the member's events_enabled preference as the view does. A failure in the browser itself has no endpoint to be recorded through.
- `resolve_toast_text (KaletaError.message_key, params)`: error_envelope in api/errors.py returns only code, message and event_id. Without message_key and params an SPA can show only the English message, which breaks the localized toasts of KAL-ERR-001 to 010.
- `TransactionService.signed_amount`: The service returns a signed amount, but TransactionResponse has no signed field. It does carry type and transfer_direction, so a client could otherwise only repeat the rule: income and an incoming transfer are positive, everything else is negative, and zero shows no sign.

**Rules to move out of the view**

- Auto-post policy: once per session, only when signed in and the preference is on, with the member's overdue window or 30 days as the lookback; payment_calendar.py and planned_transactions.py repeat the lookback default. (`src/kaleta/views/auto_post.py:32` → PlannedTransactionService (a run-once-per-session method) plus a server-side preferences schema)
- Filing a report is two steps: create the row, then schedule delivery with logs included only when the operator allows it. (`src/kaleta/views/bug_report_dialog.py:205` → BugReportService (one submit method))
- Log lines are attached only when the user ticks the box, and come from the server's buffer for that session, never from the client. (`src/kaleta/views/bug_report_dialog.py:182` → BugReportService and a BugReportCreate schema with an attach_logs flag)
- The prefilled GitHub issue link carries the summary, ids, version and route, but never the description or the log excerpt; the title is cut to 120 characters. (`src/kaleta/views/bug_report_dialog.py:48` → BugReportService, returned as a field of a BugReportResponse)
- Error text is chosen by message_key with params, falling back to the English message. (`src/kaleta/views/error_handling.py:145` → The API error envelope in kaleta.api.errors)
- The last 20 event ids seen by a client are remembered and offered for a report; the tray appears only when an event id exists. (`src/kaleta/views/error_handling.py:58` → SPA error store; the id already arrives in the error envelope)
- Logout is a sequence: audit event, clear the session and lock the data key, then rotate the storage id. (`src/kaleta/views/layout.py:465` → AuthService behind a logout route)
- Navigation entries depend on the server: Admin only for an instance administrator, API docs only when published, the demo banner only on a demo instance. (`src/kaleta/views/layout.py:564` → Session bootstrap schema (GET /api/v1/session))
- Opening a notification marks it read and then goes to its link. (`src/kaleta/views/components/notification_bell.py:152` → SPA action over the existing read endpoint)
- Fund level state: unavailable when the fund has no usable backing account or the target is zero or less, otherwise empty, partial, full or overflow. The response has progress_pct but neither the state nor a flag for a missing account; the view also computes the percent again. (`src/kaleta/views/components/reservoir.py:66` → ReserveFundService and the reserve fund response schema (state, account available))
- Amount tone: zero is neutral, income and expense follow the type, a transfer is neutral whichever way it goes. The rule is written twice, in Python and in the Vue slots. (`src/kaleta/views/components/amount_label.py:42` → One shared SPA helper, or a tone field from TransactionService)
- Preference defaults, ranges and allowed values are applied only when a view reads the stored value: for example transfer pairing 0-30 days, amount tolerance 0-100, payee distance 1-5, event retention 1-90 days, and the offered ledger page sizes and groupings. (`src/kaleta/views/settings/user_prefs.py:97` → A server-side preferences schema)

**Live behaviour**

- One-shot timers after load: auto-post at 0.01 s and the bell at 0.2 s; the bell reloads only when opened or acted on, with no polling. Tray, dialog, event ids and log buffer are kept per websocket client and dropped on disconnect; error capture and report delivery run as background tasks.

**Browser state**

- dark_mode: read at build, written by the header toggle
- sidebar_mini: read at build, written by the drawer collapse button
- nav_collapsed: open or closed state per navigation group, read and written
- demo_banner_dismissed: read and written by the demo banner
- _auto_post_due_ran: once-per-session flag for auto-post, read and written
- auto_post_due_on_startup: read, turns auto-post on
- payment_calendar_overdue_days: read, the auto-post lookback
- events_enabled: read through get_events_enabled before an error is captured
- language: read for the html lang and the notification texts
- authenticated: read through is_authenticated by auto-post; cleared on logout
- user_id: read for the bell, the bug report and error capture
- username: read for the avatar, the account menu and the logout audit event
- instance_admin: read through session_is_admin for the Admin entry
- rotate_nonce, rotate_at, rotate_purpose: written on logout to rotate the session id

**Watch out for**

- The auto-post flag _auto_post_due_ran is not in _AUTH_KEYS, so rotate_session_id carries it over sign-out and sign-in: read from the code, auto-post runs once per browser storage, not once per session. The flag is also set while the preference is off, so turning it on later posts nothing.
- KAL-NAV-009 is tagged automated and says the account menu offers to close the database, but layout.py has no such item and the test only checks Log out. The scenario needs correcting before it is used as the port's spec.
- Bug reports take their session id, event ids and log buffer from the NiceGUI client id. An SPA has no such id, so the log excerpt is empty unless a server-side session identifier replaces it. The new endpoint needs a rate limit enforced on the server and a refusal test.
- KAL-NTF-011, 013, 015 and 019 (settled loans, mark all read, muting, bell off) are covered by integration tests only; test_notifications.py covers 002 and 012. Auto-post itself (KAL-PLN-019) is manual.
- KALETA_BUG_REPORTS_ENABLED is read only by the retention scheduler; the dialog and the menu entry stay available when it is off. Decide whether the new endpoint should enforce it.
- The bell counts unread items itself, although NotificationService.unread_count holds the same rule and nothing in src/ calls it. The SPA can count listed items without read_at, or request /api/v1/notifications/?unread=true.
- Today's date for notifications and auto-post is the server's date. If the SPA supplies a date instead, reminders and postings near midnight change.
- While both stacks exist, the shell, navigation list, theme and preferences must agree between NiceGUI and SPA pages, so the preferences need one server-side store.
- Selectors such as data-palette-open, notification-bell and data-tab are used by e2e tests of other screens, so the new shell should keep them.

**Scenarios:** KAL-NAV-001, KAL-NAV-002, KAL-NAV-003, KAL-NAV-004, KAL-NAV-005, KAL-NAV-006, KAL-NAV-007, KAL-NAV-008, KAL-NAV-009, KAL-NAV-010, KAL-NAV-011, KAL-NAV-012, KAL-NTF-002, KAL-NTF-011, KAL-NTF-013, KAL-NTF-015, KAL-NTF-019, KAL-BUG-001, KAL-BUG-002, KAL-BUG-005, KAL-PLT-001, KAL-PLN-018, KAL-PLN-019, KAL-AUTH-027, KAL-ADM-007, KAL-ERR-001, KAL-ERR-002, KAL-ERR-003, KAL-ERR-004, KAL-ERR-005, KAL-ERR-006, KAL-ERR-007, KAL-ERR-008, KAL-ERR-009, KAL-ERR-010, KAL-UIX-001, KAL-UIX-002, KAL-UIX-003, KAL-UIX-004, KAL-UIX-005, KAL-UIX-006, KAL-UIX-007, KAL-PWA-001, KAL-PWA-002, KAL-RSV-001, KAL-RSV-002, KAL-RSV-003, KAL-RSV-004, KAL-TXN-006

**End-to-end tests:** `tests/e2e/test_navigation.py`, `tests/e2e/test_page_shell.py`, `tests/e2e/test_dashboard_desktop.py`, `tests/e2e/test_dashboard_mobile.py`, `tests/e2e/test_notifications.py`, `tests/e2e/test_bug_report.py`, `tests/e2e/test_demo_banner.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_icon_button_names.py`, `tests/e2e/test_button_press_feedback.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_pwa_offline.py`, `tests/e2e/test_auth.py`, `tests/e2e/test_reserve_funds.py`, `tests/e2e/test_planned_transactions.py`, `tests/e2e/test_instance_admin.py`

## Overlaps {#overlaps}

- The overdue lookback (payment_calendar_overdue_days, or 30 days) is written three times: src/kaleta/views/auto_post.py:45, src/kaleta/views/payment_calendar.py:466 and src/kaleta/views/planned_transactions.py:352. PlannedTransactionService.post_due has its own default of 30 (src/kaleta/services/planned_transaction_service.py:655).
- Three places post due planned transactions through post_due: the shell's auto-post (src/kaleta/views/auto_post.py:52), the payment calendar's post-all action (src/kaleta/views/payment_calendar.py:511) and one plan on the planned list (src/kaleta/views/planned_transactions.py:358). One endpoint with an optional planned_id could serve all three.
- Amount sign and tone differ between screens. The shared helper makes zero neutral and signs a transfer by its direction (src/kaleta/views/components/amount_label.py:42, src/kaleta/services/transaction_service.py:1282). The payment calendar shows transfers without a sign, on purpose, and does not treat zero specially (src/kaleta/views/payment_calendar.py:174). The planned list's own slot has no zero rule (src/kaleta/views/planned_transactions.py:501). Investments colours a zero gain as income (src/kaleta/views/investments.py:137).
- Alt+N is handled twice: the shell navigates to /transactions?new=1 from other pages (src/kaleta/views/layout.py:617) and the Transactions page opens its dialog directly (src/kaleta/views/transactions/page.py:552).
- Dark mode and the collapsed sidebar can each be changed in two places that write the same keys: the shell header (src/kaleta/views/layout.py:396 and :401) and Settings, Appearance (src/kaleta/views/settings/appearance_tab.py:22 and :45).
- Reserve fund percent is computed twice, in ReserveFundService.with_progress (src/kaleta/services/reserve_fund_service.py:452) and in ReservoirLevel.of (src/kaleta/views/components/reservoir.py:75).
