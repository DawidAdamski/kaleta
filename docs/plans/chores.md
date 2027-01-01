# Chore inbox

One-liners spotted mid-task: dead code, naming nits, missing guards, tiny
refactors, flaky tests. Not everything deserves a plan and an issue — see
the "Small findings" section of `AGENTS.md` for the rule of thumb.

**How to use it**

- Add a one-line checkbox while the finding is fresh. Say where it is and
  why it matters; a line nobody can act on six weeks later is worse than
  no line.
- Fix it *here* only if it belongs to the branch you already have open —
  same file or area, trivially small. Never as a drive-by on an unrelated
  branch (Working Agreement §9).
- Triage periodically: tick it off, or promote it to a plan in
  `docs/plans/` when it turns out to span layers or need a design
  decision.

---

## Open

- [x] `.text-slate-400` mapped to `--k-disabled` (`theme.py`), which is 2.18:1 on a
      card in light mode and 2.91:1 in dark, below the 4.5:1 that text needs. Now
      `--k-muted` (5.70:1 / 6.35:1). From the
      [modern web audit](../ux/modern-web-audit.md), done in
      [axe-accessibility-gate](archive/axe-accessibility-gate.md).

Found by axe (KAL-UIX-002). Fixing one means also taking its entry out of `KNOWN`
in `tests/e2e/test_accessibility.py`; the test fails until you do.

- [x] Inactive tabs are too pale: on `/budgets` "Overview" and "Plan" are 3.82:1
      on the page ground, because Quasar puts `opacity:.85` on an inactive tab on
      top of `--k-muted`. `.k-tabs .q-tab` in `theme.py`. Fixed with the 2b
      fidelity pass: `.k-tabs .q-tab--inactive{opacity:1}`.

- [ ] Accent text on the page ground is 4.17:1 (`--k-accent` on `--k-ground`):
      the flat primary buttons "Load template" on `/categories` and "Open Builder"
      on `/reports`. `--k-accent-text` is the darker shade meant for text.

- [x] Split bar segments have a label and no role, so a screen reader may ignore
      the label: `dashboard_widgets/safe_to_spend.py` and `net_worth.py`. Give
      them `role="img"`. Done in spa-insight-wave-c: the SPA's safe-to-spend
      segments have `role="img"`; the net worth page's segments carry no label.

- [ ] The report builder's filter chips ("Filter by Accounts", "2 accounts") and
      the sentence's slots open their menus on a click only: each is a `div` with
      a `ui.menu`, not a tab stop (`reports/config_zone.py`). Found in
      [pointer-only-controls](archive/pointer-only-controls.md), outside its table; the
      filter's × became a button there, and clearing a filter leaves the focus on
      the page, as the empty chip has nothing to take it.

- [ ] The row checkbox in the ledger has no name
      (`components/transaction_table.py`); the one in `payees.py` is built the
      same way. Name it after the row, or "Select row".

- [ ] Quasar's loading bar is a `progressbar` without a name. It shows only while
      a request runs, so the test waits for it to go and has no `KNOWN` entry.

- [x] `scripts/test_db.sh` leaves `max_wal_size` at 1 GB while the data directory
      is a 1.8 GB tmpfs here. After two days of runs the server stopped in the
      middle of `verify.sh` with "No space left on device", which looks like 77
      failing tests. Start it with `-c max_wal_size=256MB`. Until then:
      `./scripts/test_db.sh down`, then `up`.
      (Fixed in `fix/test-db-wal-cap`: `-c max_wal_size=256MB -c min_wal_size=32MB`.
      On 2026-12-15 it filled within a single `verify.sh` under load; after the
      fix one full run left the tmpfs at 46 %, WAL 256 MB.)

- [ ] `scripts/test_db.sh up` can report ready too early on a fresh container.
      The image's entrypoint first runs a temporary server for initdb, and
      `pg_isready` answers from that one; a `psql` right after `up` then failed
      with "No such file or directory" on the socket while the real server
      started. Wait for the final server, e.g. by checking over TCP
      (`pg_isready -h 127.0.0.1`), which the init server does not listen on.
      Found 2026-12-15 in `fix/test-db-wal-cap`.

- [ ] The gate writes its record after the session's last turn, minutes after the
      report that tells the owner to commit it, so a commit made in between
      leaves the decision out. It happened twice. `page-shell-semantics.jsonl` got
      its `done` record in a later PR. `axe-accessibility-gate.jsonl` never will:
      the record was discarded by mistake, so that log ends on a `block` caused by
      the test database running out of space. The gate did pass on 2026-12-13
      at 19:33 UTC (mode B, diff 602dba781dbc3606), before #486 was merged; the log
      is left as it is, because a record written by hand would not be evidence.
      To fix: have the goal-mode report say to wait for `result: done` in
      `scripts/plan_goal.sh status`. (Harness change, ADR-39.)

- [ ] `static/fonts/inter-var.woff2` (352 kB) is shipped but no `@font-face`
      uses it since the restyle. Delete it. From the same audit.

- [ ] `tests/e2e/_ports.py` `pick_free_port()` is called ~10 times back to back
      at import; two calls could in theory return the same OS-ephemeral port
      before either binds. Odds are negligible and a collision is self-announcing
      (bind fails, `_wait_for_server` errors loudly), but to remove it entirely:
      keep a module-level set of issued ports and retry on a repeat. (reviewer
      nit on `e2e-parallel-isolation` / PR #325.)

- [x] The `nav.budget_plan` i18n key (en/pl) was unreferenced since the sidebar
      entry was dropped in `budgets-unification-slice-1` (the planning grid is a
      Budgets tab now). The `nav` list in `views/layout.py` is a static set of
      explicit `nav.*` keys with no dynamic lookup, so the label orphan was safe
      to drop ahead of the `/budget-plan` route removal ("or sooner"). Removed
      from both locales; the page's own `budget_plan.*` block (month labels, etc.)
      stays — it is still used by the Budgets tab.

- [x] **`Deploy Pages` CI job failed on every push to `main`** (5× in a row as of
      2026-10-24). `.github/workflows/pages.yml` runs `uv run mkdocs build
      --strict`, which promotes MkDocs WARNINGs to errors (exit 1). The fatal one:
      `docs/deploy-k3s.md` linked to `../deploy/postgres/init-app-role.sql`, a file
      *outside* the `docs/` tree, which MkDocs cannot resolve. Fixed: both links
      now point at the GitHub blob URL (matching `docs/deployment.md`). Secondary
      (INFO, not fatal, left as-is): several archived `plans/` pages are not in
      the `nav`.

- [x] `IrregularItemService.create_funding_plan` dedupes a planned transfer by
      `existing.amount == plan.monthly_total` (`irregular_item_service.py`).
      Now that the gifts total folds into `monthly_total` (`gifts-irregular-fund`),
      changing the gift list moves the proposed monthly amount, so a second
      transfer can be planned next to the now-stale one. Pre-existing behaviour
      (a stored-item edit already does this), not a regression — but gifts make
      it easier to hit. Consider keying the dedupe on the fund/route rather than
      the exact amount, or updating the existing active plan in place.
      Fixed in `funding-plan-refresh-amount` (KAL-IRR-006): the dedupe now keys
      on the route (source → fund account), not the amount; an equal amount
      still conflicts ("already planned"), but a changed contribution refreshes
      the one transfer's amount in place instead of adding a second.

- [x] Two orphaned i18n keys in `settings` (pre-existing, spotted during
      `settings-seed-panel-unify`): `settings.dark_mode` and
      `settings.rate_label` have no `t()` reference anywhere in `src/` or
      `tests/` (the `dark_mode` hits are `app.storage.user["dark_mode"]`, a
      different thing). Drop both from `en.json`/`pl.json`.
      Dropped in `i18n-hygiene-orphans-and-gender` (both locales).

- [x] `scripts/seed.py` (and so Settings → Data → Example data) fails on a
      fresh registry-layout family: the `taxonomy` seeder inserts the 8
      `CANONICAL_TAGS`, which the new family already has, and dies on
      `uq_tags_name_bidx`. Skip tags that exist, as it already does for the
      subscription children. Found while measuring the compose stack for
      `self-host-guide`.
      Fixed in `seed-fresh-family-canonical-tags`: the seeder now skips
      canonical tags already filed (by blind index), like the subscription
      children. Confirmed live in dogfooding ("seed everything" on a fresh
      family); it succeeded after a wipe+reseed because the wipe clears the
      tags first. Covered by KAL-PLT-011.
- [ ] `docs/plans/README.md`: the archived `postgres-only` row has Effort and
      Status swapped (`archived | draft`), and `scripts/plan_archive.sh` makes
      the same swap on every run (the archiver corrected it by hand for
      `instance-admin-panel`).
- [ ] Any WARNING+ logged after `_register_views()` but before `ui.run()`
      crashes startup ("ui.page cannot be used in NiceGUI scripts…"). The log
      ring buffer's session resolver `views/error_handling.current_client_id`
      touches `context.client`, and that access outside a page flips NiceGUI
      into script mode. Guard it (e.g. return `None` while
      `not app.is_started`) so a late startup log line cannot kill the app.
      Found while wiring `warn_secure_cookie_in_debug()`, which now runs early
      in `run_web`/`run_app` to stay clear of it.

- [ ] Reports render the service's English display strings, in every locale.
      `SavedReportService` returns *words*, not keys: column headers
      (`"Category"`, `"Total Amount"` …, `saved_report_service.py:535-540`,
      `:584-629`), `_WEEKDAY_NAMES` (`:39`), the `type` dimension's raw enum,
      and the `"Uncategorised"` / `"No Institution"` fallbacks. A Polish
      session reads them in English in the table's column heads, the bar rows'
      labels and the pivot's column heads. `reports.dim_*`, `reports.metric_*`
      and `reports.type_*` already hold every one of those words. Durable fix:
      the results carry dimension/metric *keys* (and weekday ordinals) and the
      views resolve them through `t()` — a shape change across both result
      types, so it wants a plan rather than a line here if nobody gets to it.
      Pre-existing; `plan/reports-second-dimension-pivot` localized the pivot
      grid's own row header off the sentence and left the rest alone.

- [x] `scripts/seed.py` aborts on any alembic-created schema:
      `TransactionsSeeder` raises `KeyError: 'Żywność'` because
      `categories_by_name` (top-level only) comes back without the catalog's
      expense categories. Repro: fresh `HOME` + empty SQLite, `uv run alembic
      upgrade head`, `uv run python scripts/seed.py`. The same script on a
      `Base.metadata.create_all` schema seeds all 2362 rows, so it is model
      vs. migration drift, not the catalog. It takes
      `scripts/restyle_fidelity.py shoot` down with it — the ephemeral app it
      screenshots is seeded that way — which is why all thirteen fidelity
      reports are stale and `check all` is red on `main`. Found from
      `plan/reports-second-dimension-pivot`, whose artboard `3e` criteria
      could not be made executable because of it.
      (Already fixed on `main`: `7310c34` makes `TaxonomySeeder.count()` count
      only its own categories, so a migration-built schema seeds the full
      catalog; `b80b5f4` handles the canonical-tag collision. The SQLite repro
      predates ADR-38 postgres-only. Verified: no crash, `Żywność` present.)

- [ ] `tests/integration/test_reset_password_cli.py::global_db_restored`
      restores the shared `AsyncSessionFactory` only under postgres; on the
      default SQLite run `ResetPasswordCli`'s `configure_database(tmp_path)`
      is left pointing at the test's throwaway file for the rest of the
      session. Pre-existing — the two oldest cases skip under postgres for
      the same reason — but `plan/auth-two-factor` grew the number of cases
      that repoint the global factory from two to six, so a future SQLite
      test reaching for `with_session` would fail pointing at the wrong
      database. Capture and re-apply whatever URL was configured on entry,
      unconditionally.

- [ ] `EncryptedString` (`src/kaleta/db/types.py`) calls `_key_source()`
      *inside* `process_bind_param` / `process_result_value`, so every bind
      and every result value runs a fresh HKDF-SHA256. Invisible with the one
      encrypted column `auth-two-factor` shipped; `hosted-field-encryption`
      turns it into one derivation per row per column across a table of them.
      Memoize on `settings.secret_key` (or the tenant key version, once the
      key ring exists) so the "read at call time" property the docstring
      relies on — a rotated key takes effect without a restart, and tests can
      swap the source — still holds. Belongs to whoever picks up that plan.

- [ ] argon2 work runs synchronously on the NiceGUI event loop:
      `MfaService.disable()` does one password verify plus up to ten
      recovery-hash verifies (its own docstring prices that at roughly a
      second), and `confirm_enrolment()` / `regenerate_recovery_codes()` each
      hash ten codes in a row. `AuthService` already blocks once per login,
      so this is a 10x of an accepted pattern rather than a new one — but the
      single-process app stops serving for the duration.
      `asyncio.to_thread(...)` around the loops would free the loop and keep
      the deliberately constant cost.

- [ ] `tests/unit/db/test_encrypted_columns.py::TestStatementCacheKey`
      asserts on SQLAlchemy's private `_static_cache_key`. The invariant is
      real and worth pinning — `cache_ok = True` is a lie if the AAD is not
      part of the type identity — but a private attribute can change shape
      across point releases and would then fail as a confusing
      `AttributeError` rather than as the caching bug it is guarding against.
      A round-trip through two differently-AAD'd columns on one engine would
      pin the same thing against public behaviour.

### Carried over from GitHub issue #20

Migrated verbatim on 2026-09-23 when this file replaced the issue as the
inbox. **Not re-verified** — treat each as a lead, not a finding, and
check it still reproduces before acting on it.

- [x] `SavedReportService._flow_dimension`: unreachable final return
      references `Category` without a join — replace with `raise ValueError`
      / `assert_never` so a future new dimension fails loudly.
      Done in `chore/flow-dimension-assert-never`: both twin dispatchers
      (`_dimension` and `_flow_dimension`) now end in `assert_never(dim)`, so a
      new `Dimension` member without a branch is a mypy error (and a loud
      runtime failure) instead of a silent group-by-category. Unit tests pin
      both.
- [ ] e2e round-trip for KAL-API-001 (create via API → visible in the
      Transactions UI).
- [x] `SettingsSection._update_currency_warning` (import view): warns
      `File currency () differs from account currency (PLN)` when the file's
      currency is unknown — `validate_import_readiness` already skips on a
      falsy currency, and the warning path should too.
      (Fixed in `currency_mismatch_warning`; see
      `docs/plans/import-currency-warning-empty.md`.)
- [ ] `tests/e2e/test_navigation.py::test_every_nav_entry_routes` is flaky:
      failed once in three consecutive `verify.sh --e2e` runs on an
      otherwise green tree, passes in isolation. It clicks every nav entry
      in a loop and likely races the drawer re-render after
      `_ensure_group_expanded`.
- [ ] `tests/e2e/test_transactions.py::test_split_row_action_prearms_editor`
      and `::test_add_edit_split_transaction` are flaky: Save stayed disabled
      for the whole 10s, i.e. the split lines never balanced — the race
      `_set_split_amount` already documents, where under load the `Tab` that
      commits the first line's amount loses to the "Fill last" click. A
      deterministic fix would wait for the server to reflect the typed
      figure before clicking Fill last.
- [ ] `tests/e2e/test_transactions.py::test_split_row_indicator_and_plain_row`
      joins the two above: failed once in five full `verify.sh --e2e` runs
      on a green tree, passed either side. Same split-dialog family, same
      suspected race.
      (Reruns of these three are safe since `chore/e2e-ledger-pref-leak`:
      each attempt seeds names under its own tag, so a rerun no longer 409s.)
- [ ] `test_add_edit_split_transaction` failed once in six full
      `verify.sh --e2e` runs for a different reason: the dialog had closed
      (the save went through) but the new row was not on page 1 — the suite
      leaves 800+ movements, many dated today, so a fresh row can land past
      the 50th. Find the row through the search chip rather than
      `get_by_text(...).first` on page 1.
- [ ] `tests/e2e/test_csv_import.py::test_map_unrecognised_csv_and_import`
      (KAL-CSV-005) failed once in a full `verify.sh --e2e` run on a green
      tree, passing in isolation and with its whole file (27/27). Observed
      during `feat/import-format-first`, which touches only the import page
      and whose import tests all pass together — so a cross-file shared-state
      race, not that change. It walks Format → Upload → mapping; the suspect
      is the mapping step not being on screen yet when the panel assertion
      fires under load. A `to_be_visible` already has a 10s timeout, so the
      fix is likely waiting on the file's parse state, not a longer timeout.
- [ ] `tests/e2e/test_rules.py::test_rules_apply_during_csv_import` (KAL-RUL-002)
      failed once in a parallel `--e2e` run, passed on re-run and 2/2 in
      isolation. Same import-wizard step-node-click-under-`-n auto` fragility
      the `_goto` fix (`fix/import-step-reclick-wedge`) addressed for the
      deterministic re-click case: a raw `page.locator('[data-step=N]').click()`
      followed immediately by `expect(panel).to_be_visible()` can race the
      `_sync_step` refreshable rebuild under load. The shared `_import_step` /
      `_step` helpers across the import e2e should wait on the step node's
      `aria-current`/active state before asserting the panel, rather than
      racing the repaint.
- [ ] Payment calendar: `_out` / `_net` sum the day's subscription charges
      inside `views/payment_calendar.py`, mirroring `day_marks` beside them.
      Nothing callable from a service owns "what leaves on a day", so the
      sheet and the grid can drift apart again. — *done on
      `plan/restyle-fidelity-screens` as `services/day_totals.py::DayTotals`,
      pending that PR.*
- [x] `views/payment_calendar.py::_load_grid` returns `tuple[MonthGrid, Any]`,
      so the wizard projection sources it hands back are untyped. Name the
      type rather than leaving `Any` in a signature. — *fixed on
      `fix/payment-calendar-load-grid-type` (type is `PaymentCalendarProjection`).*
- [ ] The desktop "Needs attention" banner's rows
      (`dashboard_widgets/wizard_actions.py::_render_row`) are `div`s with a
      click handler and no `role`, `tabindex` or key handler, so each item is
      pointer-only. The phone card's rows got `role="button"`, `tabindex="0"`
      and Enter/Space on `plan/restyle-fidelity-phone-widgets`; the banner
      beside it did not.
      (Fixed: PR #349, KAL-DSH-012 — `_render_row` now sets
      `tabindex="0" role="button"` and the same
      `click`/`keydown.enter`/`keydown.space.prevent` handler loop as
      `_row_element`; covered by `tests/e2e/test_wizard_actions_widget.py`.)
- [ ] Four restyle plans spell their human sign-off `[owner]` where
      `docs/plans/README.md` defines `[manual]`:
      `docs/plans/archive/restyle-fidelity-screens.md`,
      `restyle-fidelity-shell-dashboard.md`, `restyle-dashboard-rethink.md`
      (all archived) and `restyle-fidelity-phone-widgets.md` (fixed on its
      own branch). `.claude/hooks/dod-gate.sh` only skips `[manual]`, so it
      tried to run `[owner]` as a shell command. Normalise the three
      archived ones, or teach the gate both spellings.

- [x] Reserve fund balances never follow the ledger. → promoted to
      [`accounts-ledger-balances`](archive/accounts-ledger-balances.md) (2026-09-30).
      `ReserveFundService._account_balance` (`reserve_fund_service.py`)
      reads `Account.balance`, and nothing but the seeder and the account
      form writes it — `AccountService.adjust_balance` has no caller. So a
      transfer into a fund's backing account leaves the fund card, its
      progress and the below-target warning where they were. Blocks
      `funds-savings-goals` (GOL-002) and `funds-irregular-items`
      (IRR-004/005); likely wants a plan of its own (derive balances from
      transactions vs keep a running column), since forecast and net worth
      read the same column. Found by `plan/audit-planned-vs-code`.

- [ ] `ReserveFundService.list_with_progress` runs the 12-month expense
      aggregate once per fund with `target_from_spending`
      (`_effective_target` → `target_monthly_expense`). Compute it once
      per call and pass it down if funds ever multiply. Found by review of
      `plan/funds-reserve-derived-target`.

- [x] `PayeeService.merge` (manual merge on /payees and
      `POST /api/v1/payees/merge`) does not reassign `Subscription.payee_id`,
      so subscriptions keep pointing at the deleted payee;
      `DedupeService.merge_payees` does. Make one delegate to the other.
      Found by `plan/payees-merge-suggestions-gaps`. Fixed in
      `plan/payees-identities-automerge` (it now reassigns subscriptions
      too; the two merges still exist side by side).

- [x] `WizardProjectionService._monthly_from_subscription` still amortises
      a subscription as `amount × 30 / cadence_days` (120.00 yearly →
      9.86/mo) with its own 27–33 / 350–380 cadence ranges, while the
      Subscriptions panel now counts a yearly bill as a twelfth (KAL-SUB-002).
      Reuse `subscription_service._to_monthly` and its
      `MONTHLY_CADENCE_RANGE` / `YEARLY_CADENCE_RANGE`. Found by
      `plan/subscriptions-panel-gaps`.
      Fixed in `projection-subscription-monthly` (KAL-SUB-009): the projection
      now delegates to `_to_monthly`, so the builder and the panel agree
      (yearly 120.00 → 10.00). The `_subscription_cadence_label` ranges are
      still inlined — a cosmetic duplicate, left as a separate follow-up below.
- [x] `wizard_projection_service._subscription_cadence_label` inlines the same
      27–33 / 350–380 day ranges as `subscription_service`'s
      `MONTHLY_CADENCE_RANGE` / `YEARLY_CADENCE_RANGE`. Point it at the shared
      constants too (zero behaviour change) — deferred from
      `projection-subscription-monthly` to keep that diff single-purpose.
      Done in `chore/cadence-label-shared-ranges`: the label now reads
      `in MONTHLY_CADENCE_RANGE` / `in YEARLY_CADENCE_RANGE`.

- [x] A cancellation scheduled for a future date (KAL-SUB-004) only flips
      to `cancelled` when `SubscriptionService.settle_due_cancellations`
      runs, which today is on opening `/wizard/subscriptions`. Until then,
      readers that filter on `status != CANCELLED` (unplanned radar, the
      detector's tracked-payee set, `GET /api/v1/subscriptions`) still see
      it as active. Settle at startup / in the backup scheduler tick if that
      lag ever matters. Found by `plan/subscriptions-panel-gaps`.
      (Fixed: plan/subscription-settlement-scheduler — SubscriptionSettlementScheduler settles due cancellations at startup and once per day across every active tenant schema, mirroring EventRetentionScheduler.)

- [x] Loan-linked transactions (KAL-DBT-004) are excluded from
      `ReportService` and `MoneyFlowService` only. Other income/expense
      readers still count them: `BudgetService` actuals, `ForecastService`,
      `SavedReportService`, `SalaryService`, `UnplannedRadarService`,
      `MonthlyReadinessService`, `ScenarioService`, `ReserveFundService`.
      Add `Transaction.id.not_in(loan_linked_transaction_ids())` where the
      figure means "spending" rather than "cash moved". Found by
      `plan/debts-ledger-link`. (Fixed: plan/debts-loan-linked-exclusion —
      all 8 readers now apply the loan-linked NOT IN predicate; stage_1 count
      and the reserve transfer helper left untouched by design.)

- [x] `uv run alembic check` on a fresh head DB reports index drift
      unrelated to any recent plan: `ix_categorisation_rules_pattern`,
      `ix_import_rules_filename_pattern`, `ix_import_runs_account_id`,
      `ix_import_runs_created_at` exist in migrations but not in the models
      (or vice versa). Reconcile with one migration or `index=True`. Found by
      `plan/debts-ledger-link`.
      (Fixed: plan/alembic-drift-reconcile — the two `ix_import_runs_*`
      indexes are now declared on `ImportRun`. The two `*_pattern` indexes
      are not drift: the field-encryption revision drops them on purpose,
      and the models correctly omit them; left untouched.)
- [x] Move `merchant_key_from_description` out of `subscription_service` into
      a shared helper module. The radar and `PlannedPriceDriftService` import
      it from there, and `subscription_service` now imports
      `PlannedTransactionService`. Nothing is circular yet, but the services
      are coupled. Found by `plan/recurring-to-planned`.
      (Fixed: `plan/extract-merchant-key-helper` — moved to
      `kaleta/services/merchant_key.py`, all three importers updated.)
- [x] `setup_service._sync_url` rewrites drivers with a whole-string
      `str.replace`. A password containing `+asyncpg` gets corrupted, and
      asyncpg's `?ssl=require` is not psycopg2's `sslmode=require`. Rebuild the
      URL with `make_url(...).set(drivername=...)` and translate the SSL query
      arg. Found by `plan/deps-sqlalchemy-2-1`.
      (Fixed: `plan/setup-sync-url-rebuild` — structural rebuild; the SSL
      translation was already present, the password corruption was the live
      defect.)
- [x] Report builder: on a one-dimensional month/year report with a
      change or moving-average column on, `top_n` is not applied (a trend
      needs every period), but the sentence still reads "top 10". Grey the
      top-N slot out or say "all periods" there. Found by
      `plan/reports-trend-columns`.
      (Fixed: `plan/reports-topn-label-with-trend` — `top_n_suppressed`
      helper mirrors `SavedReportService._limit`; sentence reads "all
      periods" and the picker slot goes inert. KAL-RPT-011.)
- [ ] e2e servers spawned by `tests/e2e/conftest.py` (and the secure-cookie
      one in `test_auth.py`) inherit `NICEGUI_STORAGE_PATH` from the pytest
      process, which importing `kaleta` pinned to the developer's real
      `~/.kaleta/nicegui` — so e2e session files land there, not under the
      temp `HOME`. Drop the variable from the child env, as the restart test
      does. Found by `plan/auth-session-hosted-readiness`.
- [x] With `KALETA_REDIS_URL` set and Redis unreachable, the rate limiter
      raises inside the login/MFA click handlers (fail closed, by design);
      the views do not catch it, so the user gets no message. Wrap the
      limiter calls in `views/login.py`, `views/login_mfa.py` and
      `views/settings/security_tab.py` and show a "try again shortly" toast.
      Found by `plan/auth-session-hosted-readiness`.
      (Fixed: plan/rate-limiter-login-toast, KAL-AUTH-041): limiter calls in
      all three views now catch `RATE_LIMITER_BACKEND_ERRORS` (the redis error
      the limiter raises when the backend is down) and show a warning toast
      (`common.rate_limit_unavailable`); the gate/record_failure fail closed
      (action does not proceed), while the success-path `clear()` is
      best-effort so a correct credential is not blocked by a cleanup that
      cannot reach Redis.
- [x] `MoneyFlowService` reads a transfer's direction as "lower id is the
      source leg" (`src.id < dst.id`). Rows paired after the fact
      (`TransactionService.pair_as_transfer`, import "accept") can have the
      incoming leg older than the outgoing one, so the flow is drawn
      backwards. Store the direction (or read it from which leg was the
      expense) instead of inferring it from ids. Found by
      `plan/transfers-manual-pairing`. The direction is stored now
      (`Transaction.transfer_direction`, `plan/accounts-ledger-balances`):
      join on the `out` leg instead of the id order.
      (Fixed: `moneyflow-transfer-direction` / `c631f37`, KAL-FLW-005 —
      `_net_transfers` selects the source leg by `transfer_direction == OUT`
      with a both-legs-NULL id-order fallback. Covered by an integration case
      that forces the incoming leg to the lower id.)
- [x] A planned transfer (`SalaryService.create_salary_plan`, "Pay
      yourself a salary") posts only its outgoing leg on the source
      account. The target account is named only in the description, so
      now that balances follow the ledger the money leaves one account and
      arrives nowhere. Give `PlannedTransaction` a target account and post
      both legs through `create_transfer`. Net worth's month-by-month
      history (`NetWorthService._monthly_history`) skips every transfer row,
      so it does not see that lone leg either, while the current balance
      does. Found by `plan/accounts-ledger-balances`.
      (Fixed: `plan/planned-salary-transfer-both-legs`, KAL-SAL-006.)
- [ ] Salary plans created BEFORE `planned-salary-transfer-both-legs` have
      `PlannedTransaction.target_account_id = NULL` (the migration adds the
      column without a backfill), so they still post a single leg and lose
      money on the source account. Give users a recovery path — backfill the
      target from the plan's `source → target` description where it can be
      parsed, or surface a prompt to re-pick the target. Found reviewing
      `plan/planned-salary-transfer-both-legs`.
- [x] The ledger shows every transfer leg as money out
      (`TransactionService.signed_amount` signs by type only), so the
      incoming leg of a goal contribution reads "-500.00" on the account
      it arrived on. Sign it by `transfer_direction`, which rows now
      carry. Found by `plan/funds-savings-goals`.
      (Fixed: `plan/ledger-transfer-leg-sign`, KAL-TRF-005.)
- [x] Dashboard "recent transactions" (`views/dashboard_widgets/recent_transactions.py`
      ~:70,148,150) still builds rows with the 2-arg `signed_amount`/`format_signed_amount`,
      so a transfer's incoming leg shows negative there — it now disagrees with the
      ledger after `ledger-transfer-leg-sign`. Thread `transfer_direction` through as
      the ledger's `build_table_row` does. Planned/forecast rows are fine (occurrences
      carry no direction). Found reviewing `plan/ledger-transfer-leg-sign`.
      (Fixed: plan/dashboard-recent-transfer-sign, KAL-DSH-011 — the view-layer
      `amount_label` wrappers gained an optional `transfer_direction` that passes
      through to the service, and all three widget sites thread `tx.transfer_direction`
      like `build_table_row`. Colour stays neutral for transfers per KAL-TXN-006.)
      (`page.locator(".q-menu").get_by_text(...).click()`) instead of
      `tests/e2e/ledger.pick_open_menu_option`, so they break once the shared
      instance holds enough rows to push their option out of the rendered
      slice. Sweep them onto the helper. Found by
      `plan/funds-savings-goals`.

- [x] `notify_kaleta_error` toasts `exc.message` verbatim, so service errors
      reach Polish users in English — now common with payee identity
      conflicts ("'…' is already an identity of payee '…'") and merge undo.
      Map error codes to `t()` keys. Found by
      `plan/payees-identities-automerge`. (Fixed: the `errors-i18n-*` slice
      cohorts — carrier `KaletaError.message_key`/`params` +
      `resolve_toast_text`, then every toast-reaching raise across all
      services localized; KAL-ERR-001…010. Raises that never reach a toast
      (caught-by-type, inline, API/background, unreachable) stay English by
      design, recorded in each slice plan.)

- [x] A settings validation error prints pydantic's `input_value` dict, which
      includes the start of `KALETA_SECRET_KEY` (and any other secret set in
      the environment or `.env`) on stderr at startup. Wrap `Settings()` so a
      `ValidationError` is reported by message only. Found by
      `plan/hosted-tenancy-foundation`. (Fixed: plan/settings-error-no-secret-leak)

- [x] "Seed example data" fails with `KeyError: 'Żywność'`
      (`seeders/transactions.py`) on any database built by the migrations —
      self-hosted and hosted alike, also on `main`. The migrations seed the
      Subscriptions category tree, so `TaxonomySeeder.count()` (all
      categories) is non-zero, the taxonomy step is skipped, and the later
      seeders look up categories that were never created. Tests miss it
      because they build the schema with `create_all`, which has no seed
      rows. Count only the seeder's own categories (or check for
      "Żywność"), and add a test on a migrated database. Found in the manual
      run of `hosted-tenancy-foundation`.
      (Already fixed on `main` by `7310c34` + `b80b5f4`; this entry predates the
      fix. Covered in the slow tier by
      `test_example_data.py::test_cli_and_registry_produce_the_same_dataset`.)
- [ ] **Flaky e2e `test_a_late_upload_does_not_take_the_step_you_chose`
      (KAL-CSV-028).** Failed once in a full `verify.sh --e2e` run (1 of 219)
      and passed 3/3 when rerun on its own. Under load, step panel 2 stays
      hidden for 5 s after its node is clicked (`_step` in
      `tests/e2e/test_csv_import.py`). Most likely the second file's upload
      handler finishes late and takes the step back. Look for the race in the
      view, not the timeout. Seen on `plan/auth-hosted-email-links`, which
      does not touch import.
- [ ] **Two e2e runs at once share ports and corrupt each other.** The e2e
      servers use fixed ports (8081–8086), and `_wait_for_server` in
      `tests/e2e/conftest.py` accepts whichever server answers. A second
      `pytest tests/e2e/` started during a first one logs in to the *first*
      run's instance. If that instance's `test_mfa` has already enrolled 2FA,
      every login lands on `/login/mfa` and around 200 tests error with 401s
      and timeouts. It happened when the goal-mode DoD gate ran
      `verify.sh --e2e` while `review_gate.sh`'s reviewer was running the e2e
      suite too. Fix: fail fast when the port is already bound before
      spawning, or pick free ports.
- [ ] **`test_a_days_totals_count_its_subscription_charges` fails on the 2nd
      of every month** (`tests/e2e/test_planned_transactions.py`). It seeds
      its subscription on day 2 "because no other test in this file seeds
      it". But when today *is* the 2nd, the file's other tests seed "today",
      so the cell reads `-3 273.99`, not `-12.99`. It passes alone and fails
      with its file, on `main` too (seen 2026-10-02). Fix: pick a day that is
      neither today nor seeded, e.g. the 3rd, or the 4th when today is the 3rd.
- [x] **`alembic check` reports drift that predates the models it names**:
      `ix_import_runs_account_id` and `ix_import_runs_created_at` exist in the
      migrations but not on `ImportRun`; on Postgres also `TIMESTAMP` vs
      `DateTime(timezone=True)` on `currency_rates`, `saved_reports`, `tags`,
      `reserve_funds.archived_at`, and the `fk_categories_parent_id` ondelete.
      Seen while checking `hosted-field-encryption`'s revision, which is clean.
      Fix: declare the indexes on the model (or drop them) and align the types
      in one revision.
      (Fixed: plan/alembic-drift-reconcile — revision `9f318d21f98a`.
      `ix_import_runs_*` declared on the model; FK gains `ON DELETE SET NULL`;
      the `currency_rates`/`saved_reports`/`tags` timestamps become
      `timestamptz`. `reserve_funds.archived_at` was the reverse of this note —
      the DB had `timestamptz`, the model declares a plain `DateTime()` — so it
      becomes `timestamp without time zone`, reconciling toward the model.)
- [ ] **CI does not run the suite with `KALETA_ENCRYPTION=passphrase`.**
      `hosted-field-encryption` made `uv run pytest tests/unit tests/integration`
      green in that mode on SQLite and Postgres, but only locally; add a
      matrix entry (SQLite + the Postgres job) so a regression under
      encryption is caught.
- [ ] **No `.containerignore`: every image build sends the whole repo.**
      `podman compose -f compose.hosted-dev.yml up --build` ships ~180 MB of
      build context (`.venv`, `site/`, caches, `.env`) to the builder, though
      the Containerfiles `COPY` only `src/`, `alembic*/` and the lock files.
      Seen in `hosted-supabase-rollout`. Fix: a `.containerignore` (and
      `.dockerignore` symlink) that excludes everything but those paths.
- [x] **No retention sweep for error events and bug reports in `multi` mode.**
      `main._register_event_retention_scheduler` returns early on a hosted
      instance (the tables live in every tenant schema), so events and
      reports stay until the account is deleted — `docs/privacy.md` says so.
      Seen in `hosted-supabase-rollout`. Fix: sweep each tenant schema in turn.
      (Already fixed by the `postgres-only` B2 work:
      `EventRetentionScheduler._purge_once` lists every family via
      `TenantService.list_tenants()` and purges each ACTIVE tenant's schema
      under `use_tenant(...)`; `_register_event_retention_scheduler` no longer
      returns early on hosted. Only the chore line was left unticked.)
- [ ] **`scripts/plan_archive.sh` writes the status into the wrong column.**
      Archiving `test-suite-speed` put "archived" in the Effort column of the
      programme table (Plan | Effort | Status | Depends on) and added a
      spurious "no touchpoints matched" note; fixed by hand in PR #193. Also:
      `.github/workflows/plan-archive.yml` fires for any merged `plan/*`
      branch and failed on `plan/postgres-only-programme`, which is a
      programme branch, not a plan id. Seen while archiving `test-suite-speed`.
- [x] **The password form has no per-account throttle.** `login_rate_limiter`
      is keyed by client address, so guesses against one e-mail from many
      addresses are unbounded (every backend). Seen in the review of
      `postgres-only` part A. Fix: a second limiter keyed by the normalised
      e-mail, with the same lock-out sentence.
      (Fixed: plan/login-per-email-throttle — second limiter keyed by the normalised e-mail, same lock-out sentence, same fail-closed handling.)
- [x] **`kaleta.db.base.engine` is built at import and used by nobody.**
      `create_engine()` runs when `kaleta.db` is imported and is re-exported
      from `kaleta.db.__init__`, but every session goes through
      `AsyncSessionFactory`. Seen in `postgres-only` part B2b. Deleted in
      part B3 (it was the last SQLite `connect_args` branch).
- [ ] **`SignedIn.tenant` and the `login_session` family are still optional.**
      Since ADR-38 every sign-in has a family and `rotate_session` refuses one
      without; `tenant: SessionTenant | None = None` in `auth/sign_in.py` and
      `auth/session.py` only lets a caller forget it. Seen in `postgres-only`
      part B2b. Fix: make it required and drop the `None` branches.
- [ ] **`install_data_key_resolver` may have no caller left that needs it.**
      A family's `TenantContext.key_ring` wins whenever a context is set, and
      every data session has one now; the resolver answers only outside a
      family. Seen in `postgres-only` part B2b. Fix: find what still reads a
      data key with no context, then drop the resolver (and
      `install_unlock_resolver`) or say why it stays.
- [x] **Flaky e2e `test_mfa.py::test_two_factor_authentication` at KAL-AUTH-015.**
      Once in four full `verify.sh --e2e` runs on `postgres-only` part B2b, the
      password sign-in after `clear_cookies()` stayed on `/login` with no
      message (line ~178); `test_auth.py` + `test_mfa.py` passed 3/3 together
      and the file passes alone. Cause not found — a click before the page's
      websocket is up is the suspect. Fix: find it before adding any wait.
      Seen again on `funds-irregular-items` (2026-10-12) one step earlier, at
      KAL-AUTH-014 (the first password sign-in after enrolling): 1 of 3 runs of
      the file *alone* failed in 15 s, so it reproduces without the suite —
      on `main` too (a674bc0: 1 of 4 alone), and twice running in full
      `verify.sh --e2e` on that branch at line ~178.
      **Cause found (2026-10-21).** The password step parks the MFA challenge
      reference in `app.storage.user` (`begin_hosted_mfa_challenge`) and then
      `ui.navigate.to("/login/mfa")`. `app.storage.user` (a NiceGUI
      `FilePersistentDict`) persists via a *deferred* background task; the
      navigation drops the login websocket, NiceGUI's `prune_user_storage` timer
      can evict that session's storage, and the `/login/mfa` request then
      re-reads it from the file. If the deferred write has not landed yet the
      reference is missing and `login_mfa.py` bounces to `/login`. Load starves
      the background task, so it flakes under the full suite / parallel runs and
      passes alone (isolated: 4/4). It is a real, if rare, production race.
      Mitigated for CI in `flaky-test-mfa-rerun` (the bounce signature is on the
      e2e `only_rerun` allowlist, so a retry rescues it; a real regression still
      fails all three).
      (Fixed: plan/mfa-handoff-url-ref. The password step and the magic link
      hand the challenge reference to `/login/mfa` in the URL (`?c=<ref>`), the
      way `/auth/session/rotate` carries its nonce; the page adopts it into
      storage on load, an in-process write with no cross-request file round-trip
      to lose. The `app.storage.user` write stays as a fallback. The `login/mfa`
      signature was removed from the e2e `only_rerun` allowlist, so a recurrence
      now fails the run.)
- [x] **"Fetch NBP rates" has no throttle.** Any member of any family can
      press it, and each press is one request to api.nbp.pl for the whole
      instance (idempotent, public data). Seen in the review of `postgres-only`
      part B2c. Fix: a per-instance minimum interval, or skip when today's
      table is already stored after NBP's publication hour.
      (Done: `feat/nbp-fetch-throttle` #372 — a per-instance 15-minute minimum
      interval via `SendThrottle`, locked on success and fail-open on a
      rate-limiter backend error. Scenario KAL-FXR-005.)
- [x] **Some family timestamp columns are `timestamp without time zone`.**
      The models say `DateTime(timezone=True)` (`TimestampMixin`) but the
      migrations built `tags`, `currency_rates` and `saved_reports`
      `created_at`/`updated_at` naive on PostgreSQL; `audit_log.timestamp`
      and `personal_loans.settled_at` are naive in the models too. Seen in
      `postgres-only` part B3, which dropped the "SQLite hands back naive
      datetimes" fallbacks only where the columns are `timestamptz`. Fix: one
      migration to `timestamptz` (`USING … AT TIME ZONE 'UTC'`) and the models
      to match.
      (`tags`/`currency_rates`/`saved_reports` were already made `timestamptz`
      by `alembic-drift-reconcile` — revision `9f318d21f98a`. The remaining two
      done by plan/timestamptz-audit-loan — revision `a1c7e2f84b50`: models
      gain `DateTime(timezone=True)`, and `PersonalLoanService` drops the
      `.replace(tzinfo=None)` strip. `reserve_funds.archived_at` stays naive on
      purpose — its model is a plain `DateTime()`.)
- [ ] **Household name and the "MFA on/off" column are not built.**
      `hosted-household-sharing` §5 lists both on Settings → Household; Part B
      left them out (a new `EncryptedText` column and migration with nothing
      reading it yet; a provider call per member on every render). Fix: the
      column on `tenants` or the family's settings, and an MFA status cached
      at sign-in.
- [x] **Disabling a login from `/admin` forgets the wrong revocation-cache
      entry.** `forget_revoked_member` calls `revocation_cache.forget(user_id)`,
      which keys by the *current* tenant — the administrator's family, not the
      disabled member's — so another family's member keeps a cached watermark
      for up to `TTL_SECONDS` (60 s). Seen while wiring household removal (same
      family there, so not affected). Fix: `forget(user_id, tenant_id=…)`.
      (Fixed: plan/revocation-cache-wrong-tenant)
- [ ] **The stale-write guard covers only the transaction dialog.** Part C of
      `hosted-household-sharing` refuses a save over a newer version of a
      transaction (`TransactionUpdate.expected_updated_at`). Accounts, budgets,
      planned transactions and the rest still let the last save win silently;
      each editor would pass the `updated_at` it loaded the same way.
- [x] **`safety_funds.archived_section_body` (pl) is masculine-only** — "Fundusze,
      które wycofałeś". Gender-neutral: "Wycofane fundusze. Możesz je przywrócić w
      każdej chwili." Seen by the i18n check of `funds-irregular-items`.
      Rewritten to the gender-neutral wording in `i18n-hygiene-orphans-and-gender`.
- [x] **Merging duplicate transactions drops their links.** `DedupeService.merge_transactions`
      deletes the non-keepers; a duplicate's `irregular_item_id` (and, as before,
      `planned_transaction_id`) is not moved to the keeper. Seen in the review of
      `funds-irregular-items` Part B.
      (Fixed: `dedupe-merge-keeps-links` / `c566d24`, KAL-DUP-001/002 — the
      keeper inherits `irregular_item_id` / `planned_transaction_id` from the
      lowest-id duplicate when it has none of its own; deletes flush before the
      keeper UPDATE to clear `uq_transactions_planned_occurrence`.)
- [x] **Duplicate-merge still drops `gift_id`.** The `dedupe-merge-keeps-links`
      fix carries `irregular_item_id` and `planned_transaction_id` to the keeper
      but not `gift_id` (`Transaction.gift_id`, FK `gifts.id` ON DELETE SET
      NULL) — structurally the same kind of link: the gift a transaction
      settles. Deleting a duplicate that carries `gift_id` loses that link. Out
      of scope for the original fix (which named only the first two); carry it
      the same way, with a KAL scenario + integration test. Found reviewing the
      Wave-10 dedupe lane.
      (Fixed: `fix/dedupe-merge-keeps-gift-id`, KAL-DUP-003 — the keeper
      inherits `gift_id` from the lowest-id duplicate when it has none of its
      own, carried identically to the other two links.)
- [x] **`GET /api/v1/budgets/?year=` ignores the year without `month`.** The route
      documents "Use `year` to filter by year", but `BudgetService.list` only filters
      when `month` is given, so every year's budgets come back. Seen writing the
      `budgets-annual-review` e2e. Fix: filter by `year` alone too (and a test).
      (Fixed: PR #327, KAL-API-007 — `BudgetService.list` now applies
      `Budget.year == year` whenever `year` is given, and only defaults the year
      when `month` is passed without one; covered by the `?year=` filter test.)
- [x] **The budget builder's Apply stacks handlers.** `views/budget_builder.py` calls
      `diff_apply_btn.on_click(_confirm)` on every opening of the diff dialog, so the
      n-th confirmation runs `apply` n times (idempotent upserts, but n commits). Seen
      while reusing its dialog for the annual review, which builds its own once.
      (Fixed: plan/budget-builder-apply-handler-stack, KAL-BBD-001 — `_confirm` is
      now defined and wired once at dialog-build time; `_on_apply` only sets the
      pending payload and opens the dialog. Confirmed in NiceGUI 3.18 that
      `on_click` accumulates listeners, so pre-fix a single Confirm made 2 apply
      round-trips; the e2e asserts exactly 1 post-fix.)
- [x] **`YearlyPlanService.apply` / `BudgetService.bulk_upsert` is not
      concurrency-idempotent for a brand-new plan.** Two simultaneous applies both
      INSERT the same `(category, period)` and the second hits
      `uq_budget_category_period` (`UniqueViolationError`). The handler fix above
      removed the trigger (a double Confirm), but the service itself still races if
      two applies ever overlap. Harden `bulk_upsert` (ON CONFLICT DO UPDATE, or a
      per-plan lock). Found by plan/budget-builder-apply-handler-stack.
      (Fixed: plan/budget-bulk-upsert-concurrency, KAL-BBD-002 — both writes in
      `apply()` are now atomic `INSERT … ON CONFLICT DO UPDATE` statements:
      `YearlyPlanService.upsert` on `uq_yearly_plans_year` and
      `BudgetService.bulk_upsert` on `uq_budget_category_period`. The integration
      test drives two overlapping `apply()` calls on independent connections
      (barrier-aligned), reproduces the pre-fix `UniqueViolationError` on
      `uq_yearly_plans_year`, and passes after — the whole apply path is now
      concurrency-idempotent.)
- [ ] **The plan archiver writes "archived" into the wrong column** of the gap-closing
      table in `docs/plans/README.md` (`| Plan | Issue | Effort | Status | … |`): the
      Issue column (losing e.g. `#10 IRR`) while Status keeps `draft`. Every archived row
      of that table shows it.
- [x] **Three copies of the version resolver.** `kaleta.__version__`
      (`src/kaleta/__init__.py`), `views/layout.py` (`_APP_VERSION`) and
      `views/auth_common.py` (`app_version`) each read the package version
      independently, with their own `"v0.1.0"` offline fallback. Point the two view
      helpers at `kaleta.observability.app_version()` so there is one resolver (deferred
      from `auto-versioning` Part 1 to keep that PR off the view layer — touching a view
      forces the e2e gate). (Fixed: plan/dedup-app-version-resolver — the two view
      helpers now call `observability.app_version()`, keeping only the `v` prefix at the
      call site; `__init__` stays as the canonical source the resolver reads.)
- [x] **Orphaned subscriptions i18n keys.** `subscriptions.notes_show`,
      `notes_hide` and `note_indicator` exist in both `en.json`/`pl.json` but are
      referenced nowhere in `src/` (leftovers from an earlier notes-toggle refactor;
      `rows.py::_render_sub_row_notes` no longer uses them). Drop them from both
      locales. Spotted by i18n-verifier during `subscriptions-categories` Part B.
      Dropped in `i18n-hygiene-orphans-and-gender` (both locales).
- [x] **Security assessment findings F-1..F-4 fixed.** The 2026-10-12
      assessment (`docs/security/assessment-2026-10-12.md`) recorded four
      Low/Info items, all now closed, each with a `KAL-SEC-*` regression test:
      **F-1** (`/health` info disclosure) → `health-tiered-disclosure`
      (KAL-SEC-001); **F-2** (always-on OpenAPI docs) → `api-docs-gated`
      (KAL-SEC-002); **F-3** (cookie not `Secure`-by-default with no prod
      warning) → `cookie-secure-prod-warning` (KAL-SEC-003); **F-4** (no
      server-side upload byte cap) → `upload-byte-cap` (KAL-SEC-004). Remaining
      security work is Slice C of `security-assessment`: dynamic runners (ZAP
      baseline, `schemathesis`).
- [ ] **No automated check that the sidebar omits the "API docs" link when the
      docs are gated off.** `api-docs-gated` (KAL-SEC-002) hides the link when
      `settings.api_docs_enabled` is false, but the e2e suite runs with
      `KALETA_DEBUG=true` (docs on), so the gated-off sidebar path is unverified.
      A debug-off e2e app (or a render-level test) would guard it. Low value —
      the gating logic itself is covered by `test_api_docs.py`.
- [x] **`api/v1` `update_*` endpoints return an ORM model as a Response.** The
      `update_*` handlers in `transactions/payees/institutions/categories/budgets`
      return `Service.update(...)` which is typed `Model | None`, while the
      endpoint is annotated `-> XxxResponse`; FastAPI serialises it via
      `response_model`, and every sibling `create/get/list` carries
      `# type: ignore[return-value]`. `lint-hardening-part-2` added the missing
      ignore to the `update_*` ones (they were only hidden by a stale mypy cache).
      Consider typing these returns properly (e.g. `XxxResponse.model_validate`,
      or a shared helper) and dropping the whole family of `# type: ignore`.
      Done in `chore/api-v1-typed-responses`: every handler now returns
      `XxxResponse.model_validate(...)` (lists as a comprehension), dropping all
      22 `# type: ignore[return-value]` across the 8 v1 routers (the five above
      plus `reserve_funds`/`subscriptions`/`personal_loans` list endpoints). The
      `update_*` handlers now guard on the update result (`None` → 404) instead
      of a redundant pre-`get`. Behaviour is unchanged — `model_validate` with
      `from_attributes` produces exactly what `response_model` serialised before.
- [ ] **Backup restore-from-file has no UI-level e2e.** `KAL-SET-015` is
      `@automated` only at the `BackupService` level (`tests/integration/
      test_backup.py`); the Settings → Data tab upload widget itself is
      untested, which is exactly why `data_tab._on_upload` silently broke
      on the NiceGUI 2.x→3.x upload-event API change (fixed in
      `dogfooding-bugs-wave-1` slice 1, alongside the institution logo
      upload which now has an e2e). Add an e2e that uploads a backup ZIP in
      the Data tab and confirms the restore, so the UI handler is guarded.
- [ ] **Category create reported "Nazwa jest wymagana" with a name typed
      (#4, dogfooding).** Could not be reproduced on `main`
      (`dogfooding-bugs-wave-1` slice 2): typed-name + Save creates the
      category every time, including fast-typing + immediate Save; a
      duplicate raises "already exists", not "name required". Revisit if it
      recurs on a fresh deploy — capture whether it was a non-localhost
      server and whether the name was typed fast (hypothesis: stale
      build, or an input value-sync race only visible under network
      latency).
- [x] **Enter does not submit app dialogs.** `ui.keyboard(on_key=...)` in
      the Add/Edit dialogs (categories, planned, institutions, …) never
      fires while a field is focused, because NiceGUI's `ui.keyboard`
      defaults to `ignore=['input','select','button','textarea']`. So the
      Enter-to-save wiring is dead in the normal case; only the Save button
      works. Decide on a cross-cutting fix (e.g. per-input `keydown.enter`
      submit, or a non-ignoring keyboard) rather than patching one dialog.
      Noted during `dogfooding-bugs-wave-1` slice 2.
      Promoted to the plan [dialog-enter-submits](archive/dialog-enter-submits.md).
- [x] **Subscriptions root protection is service-layer only (follow-ups from
      `dogfooding-bugs-wave-1` slice 5).** `CategoryService.delete` refuses the
      flagged root, and the Categories view hides its delete button, but: (a)
      there is no DB-level guard (a trigger/constraint) and nothing stops
      `update()` from re-parenting the root (ruled out of scope for the slice);
      (b) `views/categories.py` `confirm_delete` does not wrap `svc.delete` in
      `notify_kaleta_error`, so a stale page that still shows the (now hidden)
      delete button would surface an unhandled `ConflictError` — same gap as
      `save_add`/`save_edit`, which also don't catch. Consider a consistent
      KaletaError toast across the Categories view's mutations, and decide
      whether the root needs re-parent/rename protection too.
      (Done in `plan/spa-ledger-setup`: the page is gone, and the service refuses a
      parent, a type and a delete that would remove the root, KAL-CAT-018.)
- [x] **#19 Dashboard: account names overflow their card border (dogfooding).**
      Account-name text overflows the dashboard widget/tile; clip/ellipsis or
      wrap. UX/layout → candidate for wave 2.
      Fixed in `dashboard-account-name-overflow`: the balance-card tile binds
      its name label to the tile width so `truncate` clips to an ellipsis
      (with the full name on a tooltip) instead of the nowrap name spilling
      past the tile and the card.
- [x] **#20 Safety fund: cannot return to the "months to cover" input
      (dogfooding).** In the safety-funds view, switching to another sub-view
      and back loses the screen holding the target-months figure — no way back.
      Navigation/state bug; capture exact steps on retest.
      Repro (user): in the New reserve fund dialog, switch Fund type Emergency →
      Irregular → Emergency; the "Cover N months" + Derive controls don't come
      back. Fixed in `safety-funds-kind-toggle-visibility`: `_on_kind_change`
      read the raw Quasar `e.args` (not the option key) so the emergency-only
      rows never re-showed; now reads `kind_in.value`.
- [ ] **#21 New feature: Gifts (dogfooding).** List of people + events + amounts
      (like the annual plan); sum, divide by 10, feed as a monthly irregular
      reserve. Needs its own plan, not a chore — check against the existing
      `KAL-GFT` gifts scenario/issue first to avoid duplication.
- [x] **#22 Editing a transaction scrolls the page back to the top
      (dogfooding).** Scroll position is lost after an edit — tiring on a long
      ledger. UX bug in the transactions view → candidate for wave 2.
      Fixed in `transactions-keep-place-on-save`: edit and pair-as-transfer
      now refresh in place (keep the current page, restore the scroll offset);
      add/delete still reset to the top on purpose (see the plan's Scope).
- [x] **#23 Rules: the category picker lists only leaf/child categories
      (dogfooding).** Roots are missing (or only subcategories shown), so a
      category is hard to find when writing a rule. Bug/UX in the Rules view.
      Fixed in `rules-category-picker-hierarchy`: the real cause was a flat
      `{id: name}` option map, so a child showed as a bare name beside its root
      with no hierarchy. Now reuses `CategoryService.build_option_labels`
      ("Root → Child", tree order) — the same builder Reports uses.
- [ ] **#24 Subscriptions: the "all subscriptions" list disagrees with the
      categories, and there is no billing cadence (dogfooding).** The panel's
      list does not match what sits under the subscription categories; also add
      a per-subscription frequency (monthly/yearly). Bug + small feature —
      investigate with the subscriptions-root work (#6) and the subscriptions
      ADR.
- [ ] **#25 Transactions: "select all" fails with a search filter + grouping
      (dogfooding).** With a description-search filter AND grouping by
      month/week, the select-all checkbox does not select everything — it
      flashes an "x of y shown" state then re-renders. Bug in the transactions
      multi-select; shares the selection infra with #17 (bulk change-category),
      so plan the two as one slice.
      Investigated during `transactions-bulk-category` (#17): could NOT
      reproduce as a correctness failure. A targeted e2e (one account, 6 rows
      spread across two months, month grouping, header select-all — with and
      without an upcoming planned row) selected all 6 real rows and correctly
      excluded the planned one. The "flash" is `_on_selection` →
      `_keep_selected_rows` re-syncing when select-all ticks a planned row that
      has no checkbox; it settles to the right set. Likely needs a more
      specific repro (virtual scroll with many rows, or a pre-#263 state).
      Left open — #17 shipped on its own.
- [ ] **Debounce the ledger search input (perf, not correctness).** Each
      keystroke in the transactions search box fires its own `count`+`list`
      query; the render-token guard (`transactions-search-render-race`) keeps
      the UI correct, but a `debounce=300` on the Quasar input would cut a
      word from N queries to one. Left out of the race fix because debounce
      masks the race rather than fixing it (and hid the token from its test);
      do it purely for query load if it ever matters.
- [x] **The e2e tier flakes under timing load, which can block archival/CI.**
      `scripts/verify.sh --e2e` runs `pytest tests/e2e/` with no rerun; a
      transactions cluster (`test_transactions.py` row-count waits, a category
      picker "resolved to 2 elements") intermittently times out, then passes
      clean on re-run — same serial, deterministic order, so it is timing, not
      a code defect. It bit `plan_archive.sh` (which re-runs `verify --e2e` as
      an acceptance criterion) during the `rules-category-picker-hierarchy`
      archive. Options: add `pytest-rerun`/`--reruns` to the e2e tier only, or
      pin the specific flaky waits. (The `test_mfa` parallel flake is a related,
      already-noted instance.)
      Fixed in `chore/e2e-rerun-timeout-flakes`: added `pytest-rerunfailures`
      (dev dep) and a `pytest_collection_modifyitems` hook in
      `tests/e2e/conftest.py` that marks every e2e test
      `flaky(reruns=2, only_rerun=["Timeout.*exceeded", "strict mode
      violation"])`. Scoped to the e2e tier (path guard) and to timing
      signatures only: a deterministic failure does not match, or matches but
      fails on every attempt, so a real regression is never masked — only
      timing flakes are rescued (rule 4). Lives in the conftest, not
      `scripts/verify.sh` (a protected DoD gate script), so CI gets the same
      tolerance. Did not pin individual waits.
- [x] **F-6: container images run as root (Trivy DS-0002, High).** Neither
      `Containerfile` nor `Containerfile.full` declared a non-root `USER`, so
      the app ran as root in-container (surfaced by
      `scripts/security/scan_trivy.sh config`, recorded in
      `docs/security/assessment-2026-10-12.md`). Fixed on its own branch
      (`container-nonroot-hardening`, KAL-SEC-005, PR #309): both images add a
      dedicated non-root user (uid/gid 10001 `app`) and a `runAsNonRoot`
      securityContext in `deploy/k3s/templates/deployment.yaml` for
      defence-in-depth. Deliberately kept out of the `security-trivy-scan`
      slice (tooling only; deployment behaviour was a separate PR).
- [x] **F-8: no security response headers (ZAP baseline, Medium).** The app
      set none of the standard hardening headers — no CSP (ZAP 10038), no
      anti-clickjacking `X-Frame-Options`/`frame-ancestors` (10020), no
      `X-Content-Type-Options` (10021), no `Permissions-Policy` (10063), no
      COOP/COEP/CORP (90004) — surfaced by `scripts/security/scan_zap.sh` and
      recorded in `docs/security/assessment-2026-10-12.md`. Fixed on its own
      branch (`security-response-headers`, KAL-SEC-006): a pure-ASGI
      `SecurityHeadersMiddleware` stamps a NiceGUI-safe CSP + the smaller
      headers (HSTS only behind TLS) on every web response; a ZAP re-run clears
      10038/10020/10021/10063. Kept out of the `security-zap-baseline` slice
      (tooling only).
- [x] **F-8 follow-up: Spectre site-isolation headers (COOP/COEP/CORP, ZAP
      90004, Low).** `security-response-headers` shipped **none** of these:
      adding `Cross-Origin-Resource-Policy: same-origin` was reported to break
      NiceGUI's websocket-driven navigation in the e2e tier (the login →
      `/login/mfa` step bounced to `/login`). Done in
      `security-site-isolation-headers`: a 2026-10-21 re-investigation under a
      real browser (Playwright) found the blocker no longer reproduces — the
      websocket, the service worker and the MFA hop all work with the full set,
      MFA e2e 3/3 green with CORP alone and 3/3 with COOP+COEP+CORP. The three
      headers now ride on every response and 90004 is cleared; the original
      failure was most likely a flaky e2e mis-attributed in a one-shot bisection
      or a since-fixed race.
- [x] **Wire the headless security checks into nightly CI.** Once the Slice-2
      runners (Trivy, ZAP, schemathesis) are in, add a scheduled job running
      the server-less ones (`scan_trivy.sh` fs/config/secret, `audit_deps.sh`)
      so advisories/misconfig are caught without touching PR latency
      (`security-assessment.md` Slice 2, open question 1).
      Done in `security-nightly-ci`: `.github/workflows/security-nightly.yml`
      (scheduled + `workflow_dispatch`), one job per check.
- [ ] `scripts/plan_archive.sh` acceptance-criterion extraction is too greedy:
      it treats the first backticked token of *any* `- ` bullet under
      `## Acceptance criteria` as a shell command (`bash -c`), so a prose
      bullet that opens with a backticked **file path** (e.g.
      `` - `docs/security/README.md` lists … ``) is run as a command and
      aborts the archive (exit 126/127). Hit while archiving the Slice-2
      security plans, worked around with `--fast`. Skip bullets whose
      backticked text looks like a path (has a `/` or a known file
      extension, no leading `./scripts` / `uv ` / shell builtin), or require
      an explicit marker for runnable criteria.
- [ ] `tests/e2e/test_wizard_actions_widget.py::test_widget_ranks_items_and_links_rows`
      asserts a renewal-due subscription row is *visible* in the 12-capped
      ("+N more") "Needs attention" banner. That only holds while the
      shared-session banner is still under `MAX_ROWS` at that point: the
      subscription is info-severity (lowest rank) and sits in the tail, so
      any test seeding a competing banner item before it can push that row
      into overflow and fail the assertion deterministically. Exposed while
      adding KAL-DSH-012; worked around by asserting a11y on a top-ranked
      danger loan instead. (Lead, not a fix — the ranks test could seed on a
      cleaned slate or assert via "+N more"-aware lookup.)
- [x] **Error-message i18n: migrate the remaining ~250 KaletaError raise sites.** The carrier (message_key+params) and view wiring shipped in PR #353 (KAL-ERR-001); only the payee-identity + merge-undo first cohort was migrated. The rest still toast English. Mechanical now — convert raises to pass message_key+params and add errors.* keys, in small per-area slices referencing docs/plans/archive/errors-i18n-message-keys.md. (Done: the error-i18n programme (KAL-ERR-001…010, slices archived under docs/plans/archive/errors-i18n-*.md) localized every raise that actually reaches a `notify_kaleta_error`/`resolve_toast_text` toast across all services. The "~250" count over-counted: raises that never reach a toast — caught-by-type, rendered inline, API-only, background/CLI, or unreachable post-commit invariants — stay English by design, each recorded in its slice plan. No toast-reaching raise remains in English.)
- [ ] **Subscriptions: `next_expected_at` is not re-projected when the cadence changes.** `SubscriptionService.update()` copies payload fields as-is, so changing 30 → 365 days keeps the old monthly next date until the user edits it by hand. Found 2026-11-09; deliberately out of scope of `subscription-cadence-float-parse`.
- [ ] **Subscriptions REST API is read-only.** `api/v1/subscriptions.py` exposes only `GET /`, although `SubscriptionCreate`/`SubscriptionUpdate` and `SubscriptionService.create/update/delete` exist. Same for personal-loans, reserve-funds and net-worth (GET only). Found 2026-11-09 while fixing a subscription list — every change had to be clicked in the UI.
- [ ] **Subscription detector re-suggests a tracked subscription after it is edited.** Renaming a subscription (e.g. `GOOGLE *YOUTUBEPREMIUM` → `YouTube Premium`) or changing its amount (12.67 → 15.34) makes "Detected recurring charges" offer **Track** again for the same charges — tracked-ness seems to be matched on name/amount, not payee. Clicking it creates a duplicate. Found 2026-11-09.
- [ ] **Categorisation rules have no REST API and are import-time only.** No `/api/v1/rules`; rules can only be managed on `/rules`, and they never re-apply to existing transactions (`apply_categorisation_rules` docstring), so there is no way to back-fill history from rules. Found 2026-11-09 while categorising 15 years of imported history.
- [x] **Ledger e2e tests flake in a full run: a token search finds 3 rows instead of 2.** In one full `verify.sh --e2e` (2026-11-09, `plan/import-mbank-transfer-account-suffix`, gate attempt 2), six `tests/e2e/test_transactions.py` tests (`_filter_by_search` → `to_have_count(2)` saw 3) and `test_transactions_keep_place.py::test_editing_a_row_keeps_the_current_page` (`409 Conflict` on `POST /api/v1/categories/`, so a seed name was already taken, likely after a rerun) failed. The same commit passed them alone, after the settings files, and in a full `pytest tests/e2e/` run (273 passed). Look for shared-DB state that leaks into the ledger (an extra row matching the token, or a group/planned row) and for seeds that are not idempotent across reruns. Fixed in `chore/e2e-ledger-pref-leak`: the third row was a Month separator. `test_settings_ledger_defaults` restored grouping/page size with bare clicks in `finally`, and the browser could close before the server stored them, so every later ledger test opened on Month and 200 rows (also `keep_place`'s "Page 2"; its 409 was the rerun). The test now reads the defaults back off a fresh ledger; a probe that leaves Month set reproduces `Actual value: 3`.
- [ ] **`TestPerformance::test_aggregates_under_200ms_on_a_thousand_transactions` is wall-clock and flakes under load.** It failed at 216 ms during a gate run (2026-11-11, `plan/gifts-grid`) with a load average of ~32 from other apps, and passes alone. Consider measuring query count or a relative budget instead of absolute milliseconds. Found 2026-11-11.
- [ ] **A reserve fund whose backing account was deleted breaks the fund list.** `backing_account_id` is `ondelete="SET NULL"`, which leaves `backing_mode=account` with no account; `ReserveFundResponse`'s inherited validator then rejects the row, so `GET /api/v1/reserve-funds` returns 500. Decide: block deleting a backing account, or relax the response validator. Found 2026-11-16 in `plan/reserve-funds-api-write`.
- [x] **The tags dialog does not catch `KaletaError`.** `views/tags.py` `_save` lets a duplicate tag name surface as an unhandled `ConflictError` (before `rules-tags-api` it was an unhandled `IntegrityError`). Wrap it with `notify_kaleta_error` (a view change, needs `--e2e`). Found 2026-11-16 in `plan/rules-tags-api`. (Fixed in `plan/spa-pilot-tags`: the SPA's dialog shows the refusal at the name field, KAL-TAG-007.)
- [ ] **`TransactionService._load_tags` drops unknown `tag_ids` silently**, while the transactions route description says they must reference existing tags. Refuse them with 422 or soften the docs. Found 2026-11-16 in `plan/rules-tags-api`.
- [ ] **`GET /api/v1/reports/money-flow` has no span cap.** The new spending and merchants reports refuse ranges over 366 days (`MAX_REPORT_SPAN_DAYS`); money-flow accepts any range. Decide whether to apply the same cap. Found 2026-11-16 in `plan/reports-api-breadth`.
- [ ] **`POST /api/v1/budgets/` with an unknown `category_id` is a 500.** `upsert` lets it reach the foreign key. `bulk_upsert` now refuses unknown categories (422 `unknown_category`); the single upsert could share that check. Found 2026-11-16 in `plan/budgets-api-realization`.
- [ ] **The forecast cache is never invalidated.** `forecast_service._forecast_cache` keeps a result until restart, so a transaction added after the first forecast is not reflected (UI and `GET /api/v1/forecast/balance` alike). Key it on the ledger's last change, or expire entries. Found 2026-11-16 in `plan/forecast-api`.
- [ ] **`ForecastService.forecast_account` uses the deprecated `asyncio.get_event_loop()`** for its executor call; switch to `asyncio.get_running_loop()`. Found 2026-11-16 in `plan/forecast-api`.
- [x] **Clearing a date field on a canned report crashes the load.** `reports_canned/top_merchants.py`, `spending_by_category.py` and `money_flow.py` (custom period) call `datetime.date.fromisoformat(state["start"])` with no guard, so an emptied date input raises (TypeError on NiceGUI 3, ValueError on 4) instead of keeping the last range or showing a message. Found 2026-11-17 in `plan/nicegui-4-upgrade`.
      (Fixed in `chore/canned-report-empty-date`. `scaffold.date_range_controls` stores a field
      only once it holds a whole ISO date, so an emptied or half-typed field keeps the last range.
      Tests: `tests/unit/views/test_canned_report_dates.py` and
      `tests/e2e/test_canned_report_dates.py`; the e2e test fails without the fix.)
- [x] **A failed `tests/e2e/test_mfa.py` leaves 2FA on and fails the rest of the e2e run.** On 2026-11-17 the recovery-codes dialog took over 10 s under a full run (argon2 on the event loop, see the argon2 chore above). Enrolment had committed, so every later test got 401 from the API: 97 failed, 4 errors. Make the test disable 2FA in a `finally`/fixture teardown. Found 2026-11-17 in `plan/nicegui-4-upgrade`.
      (Misdiagnosed; no test change. The teardown already disables 2FA, in the
      `no_enrolment_left_behind` fixture. The real cause was a second e2e session on the same
      Postgres: the DoD Stop hook's `verify.sh --e2e` started while a background
      `pytest tests/e2e/` was still running, and `fresh_database_url("e2e")` ran
      `DROP DATABASE <db>_e2e WITH (FORCE)` and provisioned it again under the running suite.
      The server log shows the family schema changing mid-run, from `t_af81707e2c17` to
      `t_52ab58945093`. The teardown then failed with `relation … user_mfa does not exist`, and
      the API token, which belonged to the vanished family, got 401. This is the documented "one
      pytest session per server" limit, not a bug in `test_mfa`.)
- [ ] **`pr-review.yml` cannot post its review.** Its `--allowedTools` list is `git diff`, `git log`, `Read`, `Grep`, `Glob`: no `gh pr comment`/`gh pr review` and no inline-comment MCP tool, while the prompt asks for one review comment. The workflow is also disabled in the repo settings. Grant the narrowest posting tool when it is turned back on. Found 2026-12-09 in `plan/ci-security-hardening`.
- [ ] **Plans implemented on a non-`plan/<id>` branch are never archived.** `plan-archive.yml` only fires for `plan/*` branches, so 21 plans merged in October from `fix/…`/`feat/…` branches stayed `in-progress` until a manual sweep. Either have the workflow match a `Plan: <id>` line in the PR body, or add a CI check that flags an active plan whose PR has merged. Found 2026-12-10 in `docs/archive-merged-backlog`.
- [ ] **`plan_archive.sh` only parses backtick-wrapped touchpoint bullets.** Plans that list touchpoints as plain bullets or inline get a false "Partial coverage … verify the SHA" note in their archive. Parse plain paths too, or warn instead of writing the note into the plan. Found 2026-12-10 in `docs/archive-merged-backlog`.
- [ ] **`funds_missed_transfer` reminder is not built.** `ReserveFund` has no planned monthly transfer date to miss; the reminder needs a recurring planned transfer to the fund's account and matching it against the ledger. Deferred from `wizard-reminders` (ADR-41). Found 2026-12-11 in `plan/wizard-reminders`.
- [ ] **Self-hosters cannot point reminders at a LAN mail server.** With `KALETA_NOTIFY_CUSTOM_CHANNELS=true` the outbound guard still refuses private addresses, so a home-network SMTP relay is rejected. Consider a second flag that allows private hosts on a self-hosted instance. Found 2026-12-11 in `plan/wizard-reminders`.
- [ ] **Investments page: correct or delete a price.** The API has PATCH/DELETE /holdings/valuations/{id} (plan investments-api-gaps); the page only sets a price and shows no price history. Found 2026-12-13 in plan investments-api-gaps.
- [x] **A transaction's tags come in a random order.** `Transaction.tags` has no `order_by`, so the same row reads "Online, Card" on one load and "Card, Online" on another, and sometimes wraps to another line. Give the relationship an order (the name). It also makes the `2a` picture differ between runs, so do it before `navigation-real-links` and `pointer-only-controls`. Found 2026-12-13 in `plan/auth-forms-autofill`. (Fixed in `fix/transaction-tag-order`: the row sorts them with `by_name`, because the names are encrypted and SQL cannot.)
- [ ] **All 13 restyle fidelity reports have `open` rows**, so `restyle_fidelity.py check` fails on every artboard on `main`. Needs a plan that fixes each row or records why it stays. Found 2026-12-13 in `plan/auth-forms-autofill`.
- [x] **The `/import` case of `tests/e2e/test_accessibility.py` depends on file order.** It passes in the full suite and fails when `test_import_leave_guard.py` runs first: that file leaves an account and transactions behind, `/import` then shows an orange "Needs attention" badge, and its contrast is too low for axe. Two fixes: clean up after the leave-guard tests, and darken the badge (a real contrast problem). Found 2026-12-14 in `plan/navigation-real-links`. (Fixed in `plan/e2e-order-independence` by the badge: it wears the theme's warning token and passes axe whatever data is left. The leave-guard cleanup was not needed: many files leave stale accounts behind, so it would not have made the test order-independent.)
- [x] **The split tests in `tests/e2e/test_transactions.py` depend on how many categories exist.** They click a category without scrolling the drop-down, so a few more categories that sort before "Food …" make three of them time out. Use `pick_open_menu_option`, which scrolls. Found 2026-12-14 in `plan/dialog-enter-submits`. (Fixed in `plan/nicegui-4-2-upgrade`: the six split-line picks go through `pick_open_menu_option`. They also failed when the two files ran on their own, on `main` too: the first line's menu was still in the DOM when the second opened, and a bare `.q-menu` matched both.)
- [ ] **Creating a planned transaction does not check the target rules.** `PlannedTransactionService.create` accepts a `target_account_id` on an expense or income plan, and a target equal to the source account; `update` refuses both (`target_requires_transfer`, `target_is_source`). Call `_check_target` from `create` too. Found 2026-12-15 in `plan/planned-update-payee-target`.
- [x] **`test_wise_qif_currency_from_name_blocks_the_wrong_account` cannot survive its rerun.** It failed once under the full e2e run (3/3 passes on its own), and the rerun then died on `seed_category` with 409 because the first attempt had already created the category, so the original error is lost from the log. Seed with a get-or-create helper so a rerun can pass and show the real cause. Found 2026-12-15 in `plan/planned-update-payee-target`. (Fixed in `plan/e2e-order-independence`: the account and both categories carry a per-attempt uuid suffix, so a rerun neither hits 409 nor counts a second same-named account.)
- [ ] **The `kaleta` package has no `py.typed` marker.** mypy run on `tests` or `scripts` skips every `kaleta` import (`import-untyped`: 1462 of 3454 errors in `tests`, 38 of 80 in `scripts`), so those files are checked against `Any`. Add an empty `src/kaleta/py.typed`; real types may then surface new errors. `verify.sh` type-checks `src/` only, so nothing fails today. Found 2026-12-21 with the `readable-code` check.
- [ ] **`parse_csv` in `src/kaleta/services/import_service.py` does too much.** 37 local variables, complexity 15 and 4 levels of nesting, the most locals of any service function. Split it into smaller steps with no change in behaviour, on its own branch. Found 2026-12-21 with the `readable-code` check.
- [ ] **The irregular fund's monthly transfer has no target account.** `IrregularItemService` plans it as a transfer from the source account only, so posting it takes the money out and never puts it on the fund's account. The salary plan sets `target_account_id`; do the same. Found 2026-12-21 in `plan/spa-screen-inventory`.
- [x] **Merging categories drops their categorisation rules.** `DedupeService.merge_categories` moves every reference except `CategorisationRule.category_id`, so the merged categories' rules go with them. Move them to the kept category. Found 2026-12-21 in `plan/spa-screen-inventory`.
- [ ] **A yearly budget can lose a few groszy when spread over months.** `per_month_from_yearly_total` writes twelve equal rounded months, so 1000.00 becomes 999.96. `yearly_plan_service` spreads the remainder; use that rule in both. Found 2026-12-21 in `plan/spa-screen-inventory`.
- [ ] **The dashboard's total balance adds currencies together.** `ReportService.total_balance` sums account balances without converting them, next to a net worth that does convert. Found 2026-12-21 in `plan/spa-screen-inventory`.
- [ ] **`GET /api/v1/transactions` does not return a transaction's tags.** `TransactionResponse` has no `tags` field although a create and an update take `tag_ids`, so a client cannot read back what it wrote. Belongs to the ledger wave of `spa-api-gaps`. Found 2026-12-21 in `plan/spa-pilot-tags`.
- [ ] **`plan_runner.sh` does not allow `npm`.** Its `--allowedTools` list has no `Bash(npm *)`, so a headless session cannot run or regenerate anything in `web/` while it works; only `verify.sh` can. Decide it before the first `spa-screen-*` plan runs headless (harness change). Found 2026-12-21 in `plan/spa-gate-checks`.
- [x] **`/payees` suggests pairs that were marked "Not the same" in Housekeeping.** `DedupeService.similar_payees` does not read `DismissedPayeeMerge`, so a pair dismissed on `/housekeeping` still comes back in the look-alike suggestions of both pages and in `GET /payees/look-alikes`. Found 2026-12-21 in `plan/spa-api-payees`, and fixed there: such a pair shares no group (KAL-PAY-013).
- [x] **Polish names sort after Z.** Lists are sorted by `casefold` in Python and by Quasar in the browser, so Ćwiartka, Łakocie and Żabka stand at the end of `/payees`. Both halves do it and both have to change together: one sort key in `core/`, and the same rule (`Intl.Collator`) in `DataTable`. Found 2026-12-21 in `plan/spa-screen-payees`. Fixed at the owner's request in `plan/spa-api-payees`, for the names in `text_key` and `DataTable`.
- [x] **In dark mode a field's placeholder is drawn over its label.** "Notes" in the payee form and "New name" in the merge dialogs show both texts on top of each other. The dark theme makes the hidden placeholder visible. The SPA shares the stylesheet and looks the same. Found 2026-12-21 in `plan/spa-screen-payees`. Fixed at the owner's request in `plan/spa-api-payees`.
- [x] **The edit and delete buttons of `/payees` can be out of sight.** Long notes, or a phone, make the table wider than the page, and the buttons are in its last column. Let notes wrap, or keep the column in view. Found 2026-12-21 in `plan/spa-screen-payees`.
- [x] **Merging payees deletes contact details and notes without saying so.** Neither the merge dialog nor the suggestion mentions it, and unlike an automatic merge it cannot be undone. Say it in the question, or copy them to the payee that has none. Found 2026-12-21 in `plan/spa-screen-payees`. Fixed at the owner's request in `plan/spa-api-payees`: the question says it.
- [ ] **"1 transactions"** in the merge suggestions: `housekeeping.transaction_count` has no singular, and Polish needs three forms. Found 2026-12-21 in `plan/spa-screen-payees`.
- [ ] **Merging away the keeper of an automatic merge loses its undo.** `payee_auto_merges.keeper_id` cascades, so merging that payee into another within the 7 days deletes the record. Move it to the new keeper. Found 2026-12-21 in `plan/spa-api-payees`.
- [ ] **Deleting one side of a linked transfer probably fails.** `TransactionService.delete` leaves the other side's `linked_transaction_id`, a foreign key without an action. Read in the code, not run. Settle it with the port of `/transactions`: test it first, then decide whether both sides go. Found 2026-12-21 in `plan/spa-ledger-setup`.
- [ ] **A save that fails because the network is down says "Kaleta could not load".** `reportFailure` uses `common.load_failed` for every call. Give writes a text of their own. Found 2026-12-21 in `plan/spa-ledger-setup`.
- [ ] **"ORLEN SA" is not offered beside "ORLEN STACJA 401".** The payee detector knows the legal form "S.A." and not "SA". Found 2026-12-21 in `plan/spa-ledger-setup`.
- [ ] **Two first visits to `/subscriptions` at once may make two subscription roots.** `CategoryService.ensure_subscriptions_root_and_children` reads and then writes without `lock_category_tree`, and it commits in between. Read in the code, not reproduced. Found 2026-12-21 in `plan/spa-ledger-setup`.
- [ ] **Dismissed recurring charges are lost with a merged payee.** `DismissedCandidate.payee_id` cascades, so a charge the member dismissed may be offered again for the kept payee. Found 2026-12-21 in `plan/spa-ledger-setup`.
- [ ] **The ledger's nets add currencies together.** A week or month band and a selection total (`LedgerService`, `POST /ledger/net`) sum PLN and EUR rows as one number, as the NiceGUI page always did. Show one net per currency, or convert, before the SPA screen shows them. Found 2026-12-22 in `plan/spa-api-transactions`.
- [ ] **`PUT /transactions/{id}` with `is_split: true` stores an expense with no category and no lines.** `_check_update_categories` returns early when the row will be split, and nothing then requires lines. Refuse a split without lines on update, as create does. Found 2026-12-22 in `plan/spa-screen-transactions`.
- [ ] **`create_many` does not check plan links.** A bulk row for an occurrence already posted, or two rows for one plan and date, end in an IntegrityError and a 500 instead of a 409; it also skips the account, type and occurrence checks `create` now makes. Found 2026-12-22 in `plan/spa-screen-transactions`.
- [x] **`test_categories.py::test_move_and_promote_keep_the_transactions` can time out under a loaded full e2e run.** Its `CategoryPage.choose` scrolls the virtualised parent picker page by page and waits 2 s for the option at each step; under `-n 4` the option was once never drawn. It passed alone and after `test_transactions.py`. Type into the picker instead of scrolling, if the picker gets `use-input`, or find why the list does not draw. Found 2026-12-22 in `plan/spa-screen-transactions`. (Fixed in `plan/spa-screen-transactions`, where it failed the gate's verify: `choose` now uses the select's own keyboard search, and Home for the top-level entry, which scrolls the list to the option.)
- [ ] **`test_budget_comparisons.py::test_plan_this_year_while_seeing_the_same_month_in_past_years` failed once in a full `-n 4` e2e run.** The reference row for the previous year was not visible within 5 s after the two year buttons were clicked; the file passed 2 of 2 runs alone. The NiceGUI `/budget-plan` page is not touched by the branch where it was seen. Wait for the first reference row before clicking the second year, or find what the page does with two clicks in a row. Found 2026-12-22 in `plan/spa-screen-transactions`.
- [x] **A session cookie of a family schema that no longer exists answers 500.** After the trial database was rebuilt, a browser still holding an old cookie got `{"error":{"code":"internal_error"}}` on every page: the session check reads `<old schema>.users` and the table is gone. A family deleted while a member is signed in would do the same. Even `/logout` answers 500, so the member cannot get out without clearing the cookie. Treat a missing schema as a signed-out session and send the browser to `/login`. Found 2026-12-22 in `plan/spa-screen-transactions`. (Fixed in `plan/stale-family-session`, plan `stale-family-session`: both guards check the family against the registry, schema included, before reading it.)
- [ ] **"Post due" is written twice.** `PaymentCalendarService.post_due` repeats `PlannedTransactionService.post_due`, and `PostDueRequest` (`schemas/payment_calendar.py`) spells out 30 and 180 instead of the service's `DEFAULT_OVERDUE_DAYS`/`MAX_OVERDUE_DAYS`, which a schema cannot import. Both behave alike today. Keep one of each. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [ ] **`views/auto_post.py` reads the overdue window itself.** It does not use `overdue_window_days`, so it has no 180 cap, and a stored negative value posts nothing. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [ ] **The Budget Builder can overflow a budget amount.** `YearlyPlanService.derive` adds up the lines of one category (up to 200 a section, each up to the column's maximum), so the sum can pass `Numeric(15,2)` at the upsert: a database error instead of a 422. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [ ] **A planned self-transfer lowers the forecast.** `forecast_service.planned_delta` counts every occurrence that is not income as money out, transfers included, and `/forecast` now shows it with a minus. Older than the SPA page. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [ ] **The Budget Builder cannot save edits that change no budget row.** Edits only to income lines, or to fixed lines without a category, are kept from Apply, which stops when no budget row changes; removing a line leaves the budget rows it wrote. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [ ] **Some planned-transaction refusals are English only.** `PlannedTransactionService._check_references` raises without `message_key` or field ("Account 0 does not exist"), and a null `account_id` gets pydantic's own text. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [x] **Dead code after the planning ports.** No caller is left for `category_yearly_total`, `format_date_range_label`, the `payment_calendar.overdue_age_*` keys, or `planned.name_required`/`account_required`/`amount_required` (Settings still writes the window); `monthly_readiness._prev_month` repeats `budget_service.previous_month`. Found 2026-12-23 in `plan/spa-planning-wave-a`. Fixed in branch chore/dead-code-after-ports.
- [ ] **`restyle_fidelity.py` (harness, maintainer only) after the planning ports.** Its sources for 2c and 3c still name deleted views (`views/budget_plan`, `views/payment_calendar.py`), and `tests/unit/harness/test_fidelity_spa_artboards.py` expects the first. `shoot` serves on the fixed port 8082, which collides between lanes, and rewrites `fidelity/<id>.md` even when nothing was critiqued. Found 2026-12-23 in `plan/spa-planning-wave-a`.
- [x] **`test_quick_entry.py::test_reopened_dialog_remembers_account_and_date` can fail under a full `-n 4` e2e run.** The `ledger.py` select helper gave up scrolling the virtual list before 'mBank' was drawn ("Select option not found after scrolling"); it passed alone. Type into the select, as the categories test now does, instead of scrolling. Found 2026-12-23 in `plan/spa-planning-wave-a`. (Fixed there after `test_transactions_keep_place.py` failed the same way: `pick_open_menu_option` waits about two seconds of a still list before it calls it the bottom. That was not enough: a later gate run failed on 'mBank' again, so `TransactionForm.choose` now types the option's name and lets the select's own search draw it.)
- [x] **A category created while its parent is deleted reports a keyless error.** `CategoryService.create` commits, the delete then takes the new child with its parent, and the re-fetch raises a bare `KaletaError("… not found after commit")` with no `message_key`; `test_category_tree_races.py::test_a_parent_deleted_at_once_leaves_no_new_root` failed so in CI (`['ok', 'None']`). The tree stays right; the refusal should be `errors.category.parent_not_found`. Found 2026-12-28 in `plan/spa-planning-wave-a`. Fixed in branch fix/category-create-race: the create loads its category under the tree lock and returns it as created.
- [ ] **`openapi-typescript` and `openapi-fetch` are unmaintained; stay pinned until a trigger.** No release of either since 2026-06-15, and the author put the project in maintenance mode on 2026-09-19 with no security fixes and no hand-off (openapi-ts/openapi-typescript#2874). The generator supports only TypeScript 5 and breaks on 7, whose compiler API moved (#2841), so web stays on 5.9.3 and Dependabot's TypeScript 7 bump (#581) was closed. Revisit when TypeScript 7 is needed or either package gets a known CVE; the agreed direction is our own contract generator in `scripts/export_web.py` (types from the OpenAPI document, one call function per operation, a small `fetch` wrapper around `sessionMiddleware`), after 0.13. Found 2026-12-28.
- [ ] **The container image runs Python 3.15, the tests run on 3.13.** Dependabot's #579 moved `Containerfile` and `Containerfile.full` to `python:3.15-slim`; CI builds the image but runs the suite on 3.13, and `requires-python`, ruff and mypy target 3.13. Run the suite on 3.15 (or pin the image back) before 0.13. Found 2026-12-28.
- [x] **A report's CSV can carry a spreadsheet formula.** The SPA reports' CSV export, like the ledger's, writes a description or a name that starts with `=`, `+`, `-` or `@` as it is, so a spreadsheet that opens the file may run it. Prefix such a cell with `'` in one shared CSV writer. Found 2026-12-29 in `plan/spa-insight-wave-a`. Fixed in branch fix/csv-formula-injection.
- [ ] **Re-importing Kaleta's own ledger CSV keeps the `'` the export added.** Since `fix/csv-formula-injection` a description, payee or name that starts with `=`, `+`, `-` or `@` is exported with a `'` in front of it, also mid-cell after a `;`, tab or line break (`x;'=…`, `2026;'=1+1`); the import (no Kaleta profile, a hand-made mapping) stores the `'`. Undo it only if a Kaleta ledger profile is ever added, and only where the export put it (cell start or after those separators), not for bank files. Found 2026-12-31 in `fix/csv-formula-injection`.
- [x] **The dashboard's largest-transactions widget still uses the old service call.** The ported report reads `GET /reports/largest-transactions` (expenses that have happened); the widget keeps its own query, so the two can list different rows. Same-named categories also read alike in the report's rows. Settle both when the dashboard is ported (insight wave B). Found 2026-12-29 in `plan/spa-insight-wave-a`. (The widget now counts as the report does, done in `plan/spa-insight-wave-c`; the same-named categories are still open.)
- [ ] **Year-over-year: `/reports/period` can offer 1970 while the report refuses a year below 1971.** Start the offered years where the report does. (Its misleading "Compare Year" label was renamed "Compare" in the same branch.) Found 2026-12-29 in `plan/spa-insight-wave-a`.
- [ ] **The credit calculator's missing features.** The scenarios KAL-CRD-001 to 008 once promised a loan type select, a comparison of equal and decreasing installments, and a one-off (lump-sum) overpayment; the page never had them, and the owner chose to correct the scenarios. Build them if wanted. Also: "Total cost" adds the rounded payments, so it differs from principal plus interest by a few grosze. Found 2026-12-29 in `plan/spa-insight-wave-b`.
- [ ] **`CreditService.list_loans` does not filter on the CREDIT account type, while `list_cards` does.** Found 2026-12-29 in `plan/spa-insight-wave-b`.
- [ ] **Net worth's loans note.** Artboard 3b gives a count and a sum of the money lent out; the sheet has no personal-loan data, so the SPA page leaves the note out. Found 2026-12-29 in `plan/spa-insight-wave-b`.
- [x] **Leftovers of the report ports.** `views/reports_canned/scaffold.py` is used only by a unit test, and `reports_lib.net_worth_statement`/`_desc` are unused keys; remove them with the last NiceGUI report (wave D). Found 2026-12-29 in `plan/spa-insight-wave-b`. (Done in `plan/spa-insight-wave-d`, with `reports.chart_title`.)
- [ ] **The SPA has lost the drawing animations of the old pages.** The owner noticed on the wave B trial that charts and figures no longer draw in. Look at what ECharts' own `animation` options give first (they are not turned off in `components/charts.ts`), then at a small library (anime.js) or Vue transitions for the rest; honour `prefers-reduced-motion`. A design pass, not a port fix. Found 2026-12-29 by the owner.
- [ ] **The dashboard's total balance adds accounts in different currencies as they are.** `GET /dashboard/balance` (and the old balance card) sums account balances without conversion, while net worth converts. Found 2026-12-29 in `plan/spa-insight-wave-c`.
- [ ] **ADR-031 (SortableJS for the dashboard grid) is superseded.** The SPA grid drags with pointer events and the keyboard, with no library; mark the ADR superseded by ADR-42 and say so. Found 2026-12-29 in `plan/spa-insight-wave-c`.
- [ ] **`views/theme.py` still holds the NiceGUI dashboard's own classes and constants.** Remove what no SPA component uses when NiceGUI goes (`nicegui-removal`). Found 2026-12-29 in `plan/spa-insight-wave-c`.
- [ ] **What the NiceGUI report builder left.** `views/theme.py` keeps `SENTENCE_SLOT*` and `REPORT_RAIL`, which no Python uses now; `test_error_i18n_tail.py`'s docstring still names `views/reports/page.py`; two critic calibration cases under `tests/harness/` reference the deleted view (harness, maintainer only). Found 2026-12-30 in `plan/spa-insight-wave-d`.
- [ ] **The report builder runs a query whose `date_from` is after its `date_to`.** It finds nothing instead of refusing the dates at the period. Found 2026-12-30 in `plan/spa-insight-wave-d`.
- [ ] **A saved custom report does not show in the reports library.** The owner saved one from the SPA builder on the wave D trial and expected it among the reports on `/reports`; the library lists only the built-in reports, so a saved one is reached only from the builder. Found 2026-12-30 by the owner.
- [x] **A CSV record with fewer fields than the header crashes the parse.** `csv.DictReader` fills the missing fields with `None` and `.strip()` raises an uncaught `AttributeError`; it should be a row error. Pinned with `# Today:` in `tests/unit/services/test_import_parse_csv.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [x] **A mapping that names a column past the last one crashes the parse.** A rule saved for a wider file raises an uncaught `IndexError` on a narrower one; it should ask for the mapping again. Pinned in `test_import_parse_csv.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [ ] **A CSV with no header loses its first record.** The first line is always read as the header, even when every column is mapped by number. Pinned in `test_import_parse_csv.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [x] **An ambiguous mBank account number on upload fails silently.** The `ConflictError` escapes `handle_upload` after the file is queued: no toast, no redraw, and the file shows up on the next upload with no account. Pinned in `tests/e2e/test_import_watch_out.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [ ] **Import settings are inherited before the first parse.** A second statement with the same mBank (or Wise) number gets the first file's categories but not its account, because the mBank and Wise branches of `inherit_queue_settings` need metadata the parse has not read yet. Pinned in `test_import_watch_out.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [x] **A bulk account overwrites the account a statement number found.** `from_bulk_default` stays true after the number match, so a later bulk choice replaces it. Pinned in `test_import_watch_out.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [ ] **A file switched to mBank by hand gets no account-number match.** The match runs only on upload, so the account stays empty and Remember this mapping stays ticked. Pinned in `test_import_watch_out.py`. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [x] **Accepting an already linked transfer pair succeeds again.** Without the import page's busy guard, a second accept does not raise `ConflictError` as the comment at `views/import_view/page.py` expects; check `TransactionService.pair_as_transfer` and a double `POST /api/v1/transfer-pairs` before wave B drops the guard. Found 2026-12-30 in `plan/spa-import-wave-a`.
- [x] **`build_preview_table_rows` has no caller left.** The NiceGUI import page was its only user; the SPA reads the preview from `POST /imports/parse`. Delete it and keep its mBank description tests on `count_row_types` or the parse route. Found 2026-12-30 in `plan/spa-import-wave-b`. Fixed in branch chore/dead-code-after-ports.
- [ ] **Harness files still name the deleted import view (maintainer session).** `tests/harness/critic_cases/import-pipeline-service--m-tenant*` and the old-source list in `scripts/restyle_fidelity.py` reference `views/import_view/`. Found 2026-12-30 in `plan/spa-import-wave-b`.
- [ ] **Blind indexes in the history and its reverts.** The `before_flush` listeners of `kaleta.db.blind_index` and `kaleta.db.audit` run in import order, so in production an UPDATE's `old_data` may hold the `*_bidx` columns (History shows "name, name_bidx"), and a revert writes the snapshot's blind index back as it was instead of computing it from the restored value, which can leave it stale. Found 2026-12-31 in `plan/spa-identity-wave-a`.
- [ ] **`test_two_set_ups_at_once_add_one_tree` leaves audit rows behind.** `tests/unit/services/test_subscription_tree_lock.py` commits in the suite family and its `finally` deletes only the `Category` rows, so `audit_log` keeps its entries; `test_mfa_service.py::TestDisable::test_disable_all_on_an_empty_table_is_quiet` and `TestAuditService.test_list_for_display` then fail under some xdist orders. Found 2026-12-31 in `plan/spa-identity-wave-a`.
- [ ] **A failed webhook post logs the full webhook URL.** `logger.exception("Notification webhook failed")` in `NotificationDispatcher._webhook` (`services/notification_service.py`) carries httpx's error, which names the URL, and `observability/redact.py` does not mask a token in a URL path. Found 2026-12-31 in `plan/spa-identity-wave-a`.
- [ ] **A bind-time `StatementError` may log plaintext parameters.** The engine does not set `hide_parameters`, so when a statement fails, SQLAlchemy's message, and any log line or error event that quotes it, carries the bound values, which for encrypted columns are the plaintext before encryption. A backup restore now names only the error type, but other paths that log `str(exc)` of a `StatementError` do not. Decide engine-wide (`hide_parameters=True`, or redaction in `observability`). Found 2026-12-31 in `lane/settings-data` (spa-identity-wave-a, security review).
- [ ] **Bug report rows already in `audit_log`.** Until `bug_reports` joined `_SKIP_TABLES` in `db/audit.py`, filing and withdrawing a report audited its summary, description, contact e-mail and log excerpt; those rows outlive the withdrawal. Purge `audit_log` rows with `table_name = 'bug_reports'` in every family schema (a one-off migration or a `kaleta-admin` command). Found 2026-12-31 in `lane/settings-about`.
- [x] **The SPA's drawer lacks the API Docs and Administration entries.** NiceGUI's drawer (`views/layout.py`, below the hairline) shows API Docs when `api_docs_enabled` and Administration for an instance administrator; the SPA shell shows neither, so an administrator reaches `/admin` only from a NiceGUI page (today Settings' Security and Household tabs). Needed before Settings wave B moves the last of them. Found 2026-12-31 in `plan/spa-identity-wave-a`. Fixed in branch chore/spa-drawer-admin-docs.
- [ ] **Net worth shows no YTD delta all of January.** `delta_ytd` takes its baseline from an in-year entry other than the current month, so in January it returns None. Decide whether last December should be the baseline. Found 2027-01-01 in `fix/net-worth-ytd-january`.
- [ ] **An invitation link can take its host from the request.** With `KALETA_PUBLIC_URL` unset, `POST /household/invitations` builds the link from `request.base_url`, with no trusted-host check; behind a TLS proxy whose forwarded headers are not trusted it can also come out `http://`. Require `public_url` in production, or warn at start-up. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L4).
- [ ] **Two parallel hand-overs can leave two owners.** `HouseholdService.transfer_ownership` takes no row lock and no unique constraint keeps one owner per family; a hand-over racing a leave can leave the owner role on a removed row. Lock the tenant row and re-read both members; consider a partial unique index. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L4).
- [ ] **Invitations have no rate limit and tell whether an address is registered.** `email_belongs_to_other_account` answers any owner, and invite-then-cancel bypasses the member cap. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L4).
- [ ] **A passphrase change can race a recovery-code change or a re-key.** `change_passphrase` and `regenerate_recovery_code` do not check `key_ring.is_frozen`, and `TenantKeyStore.save` writes every key column from material loaded before the derivation, so a concurrent write can put stale values back. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L3).
- [ ] **A stolen cookie can enrol its own second factor.** Starting and confirming a local two-factor setup needs neither the password nor a step-up (as the NiceGUI card did). Decide whether setup should ask for the password. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L2).
- [ ] **Two-factor confirm does not pin the secret it verified.** `MfaService.confirm_enrolment`'s UPDATE does not check that the row still holds the secret whose code was checked; a `begin` during the hashing would enable a different secret. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L2).
- [ ] **A hosted turn-off succeeds on the password alone when the provider has no verified factor.** `HostedMfaService.disable_hosted` ignores the code in that case. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L2).
- [ ] **Sign-in verifies the password on the event loop.** `LocalIdentityService.authenticate` runs argon2 synchronously; `verify_password` was moved to a thread in wave B. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L3).
- [ ] **The admin step-up counter is keyed by a bare user id.** `auth/admin.py` keys `admin:{user_id}`, which is unique only within a family; key it by `tenant_member_ref` like `secret_guard`. Found 2027-01-01 in `plan/spa-identity-wave-b` (audit of lane L1).
- [ ] **With encryption off the owner cannot delete the account.** `POST /account/delete` asks for the data passphrase, and without a key block it answers 404 (as the NiceGUI dialog did); `GET /account/deletion` now answers `allowed: false`, so the Danger zone hides. Encryption off is debug-only: decide whether deleting should ask for the login password instead. Found 2027-01-01 in `lane/wave-b-deletion`.
