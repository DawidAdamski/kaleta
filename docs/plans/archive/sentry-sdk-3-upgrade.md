---
plan_id: sentry-sdk-3-upgrade
title: Upgrade sentry-sdk 2 → 3 for the optional error tracker
area: platform (dependencies, observability)
effort: small
status: archived
archived_at: 2026-12-15
roadmap_ref: ../../roadmap.md#5-engineering-hygiene
---

# Upgrade sentry-sdk 2 → 3 for the optional error tracker

## Intent

Dependabot's #500 bumps `sentry-sdk` from 2.75.0 to 3.1.0. Merged as is, it would take down
every instance that sets `KALETA_ERROR_TRACKER_DSN`. 3.0 removed the `send_default_pii`
option, and `init_error_tracker()` passes it. With 3.1, `sentry_sdk.init` raises
`TypeError: Unknown option 'send_default_pii'`. That call is not guarded, and it runs at
startup (`main._register_error_tracker`). CI cannot see this, because it never installs the
`tracker` extra. No test runs the real SDK.

3.0 replaces `send_default_pii` with `data_collection`, and its defaults collect *more*:
user identity, HTTP bodies, headers, cookies and file paths. Kaleta's privacy promise
(`docs/privacy.md`, "Optional error tracker") holds because `scrub_event`, the
`before_send` hook, keeps an allow-list of eight keys. This plan keeps that promise. It also
stops the SDK from collecting what the scrubber would only throw away.

What the SDK sends was checked on 2026-12-15. A capturing transport, our `before_send` and a
`logging.error` call plus one `capture_exception` gave:
- 2.75 sends two events: the exception, and a near-empty event made from the log line.
- 3.1 sends only the exception. Its logging integration is no longer enabled by default, and
  without `traces_sample_rate` there are no spans.

Both runs kept only allow-listed keys.

## Scope

1. **Dependency.** Set `tracker = ["sentry-sdk>=3.1,<4"]` and run
   `uv lock --upgrade-package sentry-sdk`. Also add `sentry-sdk>=3.1,<4` to the `dev` group, so
   the test suite always has the real SDK and CI exercises it.
2. **`init_error_tracker`.**
   - Drop `send_default_pii`.
   - Pass `data_collection=TRACKER_DATA_COLLECTION`, a module constant that turns every
     collector off. That is the migration guide's "match `send_default_pii=False`" block, plus
     `stack_frame_variables: False`: frame locals can hold decrypted ledger values, and the
     scrubber drops them anyway.
   - Keep `max_request_body_size="never"`, which 3.x still accepts.
   - Wrap `sentry_sdk.init` so a failure there logs and returns `False`, the way a missing SDK
     already does. A future SDK change must not stop the app from starting; the tracker is
     optional.
3. **Tests** (`tests/unit/services/test_error_tracker.py`): drive the real SDK through a
   capturing transport.
   - With a DSN, `init_error_tracker()` returns `True` and does not raise. This is the
     regression test for #500.
   - When `sentry_sdk.init` raises, `init_error_tracker()` returns `False` and logs.
   - `forward_exception` with a user, a request-like context and an e-mail in the message
     sends exactly one envelope item. It is of type `event`, its keys are a subset of
     `ALLOWED_KEYS`, its tags a subset of `ALLOWED_TAGS`, and its frames carry no `vars`. The
     e-mail does not appear anywhere in the serialized envelope.
   - A `logging.error` line sends nothing.
   - Each test closes the SDK client, so no test leaves a live client behind.
4. **Docs.** `docs/privacy.md` "Optional error tracker" says what is sent: only errors that
   Kaleta forwards itself, with no logs, spans or request data. The scrubber stays the last
   line of defence, and the SDK is told not to collect the rest. Also update the comment of the
   `tracker` extra in `pyproject.toml` if it needs it.

Out of scope:
- Turning on tracing, logs or any other Sentry feature.
- Running a GlitchTip or Sentry server in CI. The capturing transport stands in for it.
- Silencing the setup hint that 3.x prints to stderr at `init` (`SENTRY_AGENT_HINTS=0`).
  That belongs to the operator's environment.

## Acceptance criteria

- `uv run python -c "import importlib.metadata as m, sys; sys.exit(not m.version('sentry-sdk').startswith('3.'))"`
- `uv run pytest tests/unit/services/test_error_tracker.py -q`
- `grep -q "data_collection" src/kaleta/services/error_tracker.py`
- `./scripts/verify.sh`

## Touchpoints

- `pyproject.toml` (`tracker` extra, `dev` group), `uv.lock`
- `src/kaleta/services/error_tracker.py`
- `tests/unit/services/test_error_tracker.py`
- `docs/privacy.md`

## Open questions

- **BDD scenario?** Default: none. The tracker is operator configuration and not visible to a
  user. Its privacy guarantee is tested at the unit level, as the existing scrubber tests are.
- **Should the log-line events of 2.x come back (`LoggingIntegration`)?** Default: no.
  `docs/privacy.md` promises "the same anonymous event" as `app_events`, and that is what
  `forward_exception` sends. The 2.x log events were a side effect, and the scrubber had
  already emptied them.
- **Dependabot #500.** Default: leave it alone. Dependabot closes it once `main` has
  sentry-sdk 3.1 or newer.

## Implementation notes

- **Lock.** `uv lock --upgrade-package sentry-sdk` moved only sentry-sdk, 2.75.0 → 3.1.0. The
  `dev` group now has `sentry-sdk>=3.1,<4` as well, with a comment saying why.
- **Regression test first.** `TestRealSdk::test_a_dsn_starts_the_tracker` failed on the old code
  with the exact `TypeError: Unknown option 'send_default_pii'`, then passed after the fix. The
  fixture wraps `sentry_sdk.init` and only adds a capturing transport, so the SDK still
  validates every option Kaleta passes. Each test closes the client and clears it from the
  global scope.
- **`data_collection`.** `TRACKER_DATA_COLLECTION` started as the migration guide's block (now stricter, see below), plus
  `stack_frame_variables: False` as the plan says. It also sets `frame_context_lines: 0`, which
  the plan did not name. The source lines around each frame are code, not user data, but the
  scrubber keeps only file, line and function, so the SDK need not read them. The test
  `test_the_sdk_collects_nothing_the_scrubber_would_drop` checks that the SDK holds every key.
- **What a forwarded error sends**, from the test with a user on the scope, an e-mail in the
  message and a local variable holding a description: exactly one `event` item. Its keys are
  within `ALLOWED_KEYS` and its tags within `ALLOWED_TAGS`, no frame has `vars`, and neither
  the e-mail nor the local's value appears anywhere in the serialized envelope. A
  `logging.error` line sends nothing.
- **Typing.** With the SDK installed for dev, mypy now checks the calls. The constant is typed
  as the SDK's `DataCollectionUserOptions`, imported under `TYPE_CHECKING` from the public
  `sentry_sdk.types`, so a base install without the extra still imports the module. The hook
  passed to the SDK is `_before_send(event: Event, hint: Hint) -> Event | None`, which casts
  at the boundary to the dict-based `scrub_event` its unit tests use. No `Any` replaced a real
  type.
- **Guarded init.** A raising `sentry_sdk.init` is logged with its traceback, and
  `init_error_tracker` returns `False`. This is tested by
  `test_a_failing_init_leaves_the_app_running`.
- **Open questions, defaults taken.**
  - No BDD scenario: the tracker is operator configuration, and the unit tests cover its
    guarantee.
  - No `LoggingIntegration`: 3.x no longer turns it on, and `docs/privacy.md` now says that
    only the `app_events` errors are forwarded.
  - Dependabot #500 is left for Dependabot to close.
- **Critic finding: two claims were not true, so the code changed to make them true.**
  - "Only `app_events` errors are forwarded" did not hold. With default and auto-enabling
    integrations on, excepthook, threading and Starlette capture events by themselves.
    `init` now passes `default_integrations=False` and `auto_enabling_integrations=False`, and
    keeps only `AtexitIntegration` (it flushes the queue on shutdown) and `DedupeIntegration`.
    `test_no_integration_captures_on_its_own` asserts that the live client has exactly those
    two. 2.x had the same auto-capture, which the scrubber had trimmed; this goes beyond the
    plan's Scope, and is what the plan's promise needs.
  - "Headers and cookies are never collected" did not hold either. The migration guide's
    `denylist` mode keeps every header, cookie and query parameter that does not match its
    IP/user terms. `http_headers.request`, `cookies` and `url_query_params` now use
    `mode: "off"`, and the test checks it. 3.1 has no `response` key under `http_headers`; the
    SDK drops it and mypy refuses it, so only `request` is set.
- **Docs.** The "Optional error tracker" section of `docs/privacy.md` now lists what is sent
  and what is never collected. The `tracker` extra's comment in `pyproject.toml` still holds,
  so it did not change.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-15 (PR #518).

| SHA | Author | Date | Message |
|---|---|---|---|
| `9dc1cc7d` | Dawid Adamski | 2026-12-15 | Merge pull request #518 from DawidAdamski/plan/sentry-sdk-3-upgrade |

**Files changed:**
- docs/harness/runs/sentry-sdk-3-upgrade.jsonl
- docs/plans/README.md
- docs/plans/sentry-sdk-3-upgrade.md
- docs/privacy.md
- pyproject.toml
- src/kaleta/services/error_tracker.py
- tests/unit/services/test_error_tracker.py
- uv.lock

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
