# Screens: import

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## `/import` {#page-import}

Six-step wizard (Format, Upload, Mapping, Settings, Preview, Confirm) that imports up to 20 bank statement files (CSV, QIF, MT940, XLSX) from one in-memory queue. It ends with a summary and a review of suggested transfer pairs, and also shows account coverage and recent import history.

**State:** ported in plan `spa-import-wave-b`: `web/src/screens/import/` over `/api/v1/imports`; the view files below are deleted.

**Verdict:** port, size XL. It is the only screen that uploads and maps statements, and it is reached from the sidebar, the setup wizard and the dashboard quick action. No other page duplicates it; saved rules are managed separately in Settings, Import.

**View files**

- `src/kaleta/views/import_view/__init__.py`
- `src/kaleta/views/import_view/page.py`
- `src/kaleta/views/import_view/state.py`
- `src/kaleta/views/import_view/wizard.py`
- `src/kaleta/views/import_view/constants.py`
- `src/kaleta/views/import_view/step_indicator.py`
- `src/kaleta/views/import_view/profile_section.py`
- `src/kaleta/views/import_view/coverage_section.py`
- `src/kaleta/views/import_view/upload_section.py`
- `src/kaleta/views/import_view/upload_guard.py`
- `src/kaleta/views/import_view/metadata_section.py`
- `src/kaleta/views/import_view/queue_section.py`
- `src/kaleta/views/import_view/mapping_section.py`
- `src/kaleta/views/import_view/settings_section.py`
- `src/kaleta/views/import_view/preview_section.py`
- `src/kaleta/views/import_view/summary_section.py`
- `src/kaleta/views/import_view/transfer_section.py`
- `src/kaleta/views/settings/user_prefs.py`

**Service calls**

- read: `AccountService.list`, `AccountService.list_with_activity`, `AccountService.is_stale`, `CategoryService.list`, `CategoryService.build_option_labels`, `ImportService.list_recent_runs`, `ImportService.parse_queued_file`, `ImportService.transfer_review_window`, `ImportService.suggest_transfer_pairs`, `ImportPipeline.resolve_account`, `ImportPipeline.build`, `ImportRuleService.match`, `ImportRuleService.suggest_filename_pattern`, `import_service.build_preview_table_rows` and `import_service.count_row_types` (the preview's first 20 rows, signed amounts and the expense, income and transfer counts, from raw parsed rows without an account or categories), `import_service.inherit_queue_settings`, `import_service.validate_import_readiness`, `import_service.currency_mismatch_warning`, `import_service.default_remember_mapping`, `import_service.decode_upload` (the encoding shown in the mapping caption), `import_service.build_known_account_digits`, `import_pipeline.upload_exceeds_limit` (the server-side size cap, KAL-SEC-004), `import_profiles.iter_ui_profiles`
- write: `ImportService.accept_transfer_pair`, `ImportService.dismiss_transfer_pair`, `ImportService.detect_and_link_transfers`, `ImportPipeline.apply`, `ImportRuleService.upsert_from_import`, `ImportRuleService.touch_last_used`

**API gaps**

- `ImportService.parse_queued_file`: No parse or inspect endpoint returns headers, sample rows, detected mapping, total rows, encoding, statement metadata, row errors and error line numbers. POST /imports?dry_run=true returns only account_id, profile, the final rows (with a duplicate flag), new_payee_names and transfer_window. It answers 422 for an unmapped CSV or when no account can be resolved, and it always requires both default categories, while the page parses before any of these is chosen.
- `ImportPipeline.build`: POST /imports accepts no column mapping and no profile; it uses only a mapping saved in a filename rule, or header detection. Mapping by hand without saving a rule, and re-parsing after each picker change, are impossible through the API.
- `import_service.validate_import_readiness`: Only POST /imports?dry_run=true reaches this check without writing. It answers 422 for a missing account or a currency mismatch. It needs the whole file and both category ids, the 5000-row cap applies, and the error body carries only code and message, not the i18n key or params. The page checks readiness (account, both default categories, matching currency for mBank and Wise) before every import.
- `ImportPipeline.apply`: The endpoint caps a file at KALETA_API_IMPORT_MAX_ROWS (5000) and refuses the same file for the same account with 409 unless allow_reimport=true; the page has neither limit. ImportResponse.skipped carries only row_index and reason, while the summary lists date, amount and description. A client can join them by row_index with the rows of an earlier dry run, at the cost of an extra upload.
- `ImportService.transfer_review_window`: POST /imports takes no pairing_days, so the returned transfer_window is always widened by the default and ignores the user's setting. There is also no window for a run of several files.
- `ImportPipeline.resolve_account`: No endpoint resolves a file's account. A dry run returns only account_id, without the source (rule or statement number), rule_id or number_account_id that drive the rule chip and the Remember default.
- `ImportService.list_recent_runs`: No endpoint lists import runs; the history panel needs date, filename, account name, imported count and skipped count for the last 20.
- `AccountService.list_with_activity`: GET /accounts returns AccountResponse without newest_transaction_date, last_import_at or last_import_filename. AccountActivityResponse exists in schemas/account.py but no route uses it, and nothing returns the stale flag.
- `ImportRuleService.match`: /import-rules has CRUD only. There is no match-by-filename endpoint, so a client would have to copy the glob, specificity and last-used ordering.
- `ImportRuleService.suggest_filename_pattern`: No endpoint returns the suggested filename pattern shown beside Remember this mapping.
- `ImportRuleService.upsert_from_import`: POST /import-rules always creates, so it would duplicate an existing pattern; no upsert-by-pattern exists. ImportRuleCreate.column_mapping is an untyped dict.
- `ImportRuleService.touch_last_used`: No endpoint updates last_used_at and POST /imports does not do it either, so the tie-break between equally specific rules goes stale for API imports.
- `ImportService.suggest_transfer_pairs`: GET /transfer-pairs/suggestions limits max_days_apart to 1-14 (the user setting allows 0-30) and the range to 92 days, so a quarterly statement plus margins can get 422. Legs carry account_id but not the account name.
- `ImportService.accept_transfer_pair`: POST /transfer-pairs takes no amount_tolerance and uses the service default, so a pair suggested under a larger user tolerance (up to 100) can be refused on accept.
- `ImportService.detect_and_link_transfers`: No accept-all endpoint; a client would have to post each pair separately.
- `iter_ui_profiles (import_profiles)`: The list of bank profiles (key, label, icon, enabled) has no endpoint, nor do the client-side limits max_upload_bytes and accepted extensions. An SPA would hard-code them.
- `user_prefs.get_import_skip_duplicates_default / get_transfer_pairing_days / get_transfer_amount_tolerance`: These preferences live in NiceGUI's app.storage.user; no route in api/v1 reads or writes them.

**Rules to move out of the view**

- Order of filling a new file's settings: filename rule, then values inherited from earlier files (never over the rule's), then the bulk account, then parse, then the mBank statement number. (`src/kaleta/views/import_view/page.py:504` → ImportPipeline (new prepare or inspect step)) Moved (wave A): `ImportPipeline.prepare_file` (rule, inherited values, bulk account, parse) and `ImportPipeline.match_statement_account` (the statement number, after the page queues the file).
- Applying a matched rule: use its account if it still exists, and its mapping only if at least one main column is set. The same column test is repeated as _MAPPING_FIELDS in ImportPipeline. (`src/kaleta/views/import_view/page.py:429` → ImportPipeline) Moved (wave A): `ImportPipeline.rule_settings` and `ImportPipeline.usable_rule_mapping`, which `parse_upload` uses too.
- Remember this mapping starts unticked when the account found by the statement number equals the file's chosen account. The view makes this comparison; the match itself and the starting value are already in services. (`src/kaleta/views/import_view/page.py:426` → ImportPipeline.resolve_account result, exposed in the parse response) Moved (wave A): `StatementMatch.auto_matched` and `remember_mapping` from `ImportPipeline.match_statement_account`.
- The bulk account applies only to files with no rule and either no account or one set by an earlier bulk choice, and never to done, failed or importing files. (`src/kaleta/views/import_view/page.py:840` → ImportService (queue settings helper); also page.py:453) Moved (wave A): `ImportService.bulk_account_may_change`, used by the bulk change and by `prepare_file`.
- A parse result maps to a file status: ok is ready, needs_mapping is needs_mapping, anything else is failed. (`src/kaleta/views/import_view/page.py:237` → Status field on a parse response schema in schemas/imports.py) Moved (spa-import-wave-a W1): `ParseQueuedFileResult.status`, a `schemas.imports.ParseStatus`; the view maps it to its file status.
- Importing one file is several transactions: build and apply, then save the remembered rule (only if ticked and an account is set), then touch last_used_at. A failure to save the rule only warns and keeps the import. (`src/kaleta/views/import_view/page.py:599` → ImportPipeline.apply (remember option)) Moved (wave A): `ImportPipeline.import_file` with `RememberRule`; a rule failure comes back as `FileImportResult.rule_error`.
- With no account chosen the import is refused on purpose, instead of letting the pipeline pick one by rule or number. (`src/kaleta/views/import_view/page.py:604` → ImportPipeline / POST /imports (explicit-account flag)) Moved (wave A): `ImportPipeline.import_file` raises `ValidationError` (`import.select_account_hint`) without an account; POST /imports is unchanged.
- The transfer review window is the date span of all parsed rows of all done files, widened by the pairing days; no done rows means no review. (`src/kaleta/views/import_view/page.py:721` → ImportService.transfer_review_window over import run ids) Moved (wave A): `ImportService.merge_transfer_windows` over each done file's `ImportOutcome.transfer_window`, not over run ids: a run stores the dates of imported rows only, and the window spans skipped duplicates too.
- Own-account digits for the preview use the statement's number, else the stored one, and learn numbers saved by earlier files in the batch. (`src/kaleta/views/import_view/page.py:127` → ImportPipeline preview (build already reloads them)) Moved (wave A): `BatchAccountNumbers` in `import_pipeline.py` (`known_digits`, `target_digits`, `learn`).
- The step a file is waiting on is derived from its status and settings readiness, and bank profiles have no mapping step. (`src/kaleta/views/import_view/state.py:72` → Parse response schema (readiness and blocking reason); the navigation itself stays in the client. Also wizard.py:49) Moved (wave A): `ImportService.file_readiness` (`FileReadiness`: stage and reason) and `ImportService.has_mapping_step`; the schema is wave B's.
- Accounts are listed with those without activity first, then oldest activity, then name; the service sorts by name only. (`src/kaleta/views/import_view/coverage_section.py:39` → AccountService.list_with_activity) Moved (wave A): the page asks for `AccountOrder.ACTIVITY`; equal dates are now ordered by the app's name order (`text_key`), not `str.lower`.
- A column is marked auto while its picker still holds the column the importer, a rule or another file filled in. (`src/kaleta/views/import_view/mapping_section.py:96` → Parse response schema (detected mapping beside current mapping)) Moved (spa-import-wave-a W1): `ParseQueuedFileResult.detected_mapping` beside `column_mapping`, compared by `import_service.auto_detected_fields`.
- Parse errors tied to a listed row are secondary, others block. The link is made by parsing the English text 'Row N:'. (`src/kaleta/views/import_view/mapping_section.py:143` → Structured row errors in schemas/imports.py) Moved (spa-import-wave-a W1): `ParseQueuedFileResult.row_errors` (`RowError`: line, message key, params, English text) and `file_errors`; `row_error_line` is gone.
- Uploading onto a queue where every file is done or failed starts a new run, and the user is told when a failed file was cleared. (`src/kaleta/views/import_view/page.py:472` → Client queue store, with characterisation tests (no service owner while the queue is client-side))
- Settings of the last file carry over to the next run. A snapshot is kept when a run finishes or Start new import is pressed, and it is used only when the queue has no other file. (`src/kaleta/views/import_view/page.py:200` → Client queue store; also page.py:371 and page.py:697)
- When no safe filename pattern can be suggested, the pattern field shows the literal file name. Any later settings change writes that name back as the pattern, so a ticked Remember saves a rule for that exact file. If nothing is written back, the service gets no pattern, its own suggestion is empty and the save fails with a warning. (`src/kaleta/views/import_view/settings_section.py:62` → ImportRuleService.upsert_from_import; also settings_section.py:74)
- Import all takes only files with status ready, skips the rest, continues after a file fails, and ignores a second click while a run is going. (`src/kaleta/views/import_view/page.py:665` → Client queue store)
- Only one accept, dismiss or accept-all of transfer pairs runs at a time, so a double click raises no conflict (KAL-TRF-004). (`src/kaleta/views/import_view/page.py:755` → stays in the client)

**Live behaviour**

- No timers or polling. Everything runs over the websocket: files auto-upload with one handler per file, each mapping change re-parses the whole file on the server in a background task, and Import all loops over ready files repainting status after each. The queue with raw file bytes lives only in server page memory, and a beforeunload guard warns before it is lost.

**Browser state**

- import_skip_duplicates_default: read, initial value of Skip duplicates for each new file
- transfer_pairing_days: read, clamped to 0-30, used for the review window and pair suggestions
- transfer_amount_tolerance: read, clamped to 0-100, used to suggest, accept and accept-all transfer pairs

**Watch out for**

- docs/plans/spa-screens-import.md says the queue survives navigation today, but state.py:163 and KAL-CSV-042 say it is deliberately not persisted, because a server store would hold plain-text statement rows; only a leave prompt protects it. Decide where the queue lives from that fact.
- The page and POST /imports share build and apply but differ before them: the page parses with an explicit profile and mapping and has no row cap, duplicate-file refusal, account lock or idempotency key. Moving to the endpoint changes behaviour unless the owner accepts these.
- inherit_queue_settings runs before the first parse (page.py:508), when metadata is still None, so its mBank and Wise branches that inherit the account cannot fire on upload. A port that parses first would silently change this.
- An ambiguous mBank account number raises ConflictError from resolve_account, and handle_upload (page.py:533) does not catch it after the file is already appended to the queue. Characterise this before porting.
- When the statement number replaces a bulk account (page.py:424), from_bulk_default stays true, so a later bulk change can overwrite the number match.
- Changing a file's format after upload re-parses it, and clears its mapping for mBank, but does not run the account-number match again; that runs only in handle_upload (page.py:532). A file switched to mBank by hand gets no automatic account and Remember stays ticked.
- KAL-CSV-002, KAL-CSV-003, KAL-CSV-012, KAL-CSV-016 and KAL-TRF-004 were automated in spa-import-wave-a; CSV-012 and TRF-004 test the NiceGUI page and must be ported with it.
- Without a server-side draft, every mapping change would send the whole file again (up to 50 MB); parsing in the browser would instead duplicate the bank parsers in TypeScript.
- The e2e tests depend on NiceGUI and Quasar markup and on data attributes such as data-step-panel, data-queue-row and data-transfer-pair, so the new screen should keep those hooks.

**Scenarios:** KAL-CSV-001, KAL-CSV-002, KAL-CSV-003, KAL-CSV-004, KAL-CSV-005, KAL-CSV-006, KAL-CSV-007, KAL-CSV-008, KAL-CSV-010, KAL-CSV-011, KAL-CSV-012, KAL-CSV-013, KAL-CSV-014, KAL-CSV-015, KAL-CSV-016, KAL-CSV-017, KAL-CSV-018, KAL-CSV-019, KAL-CSV-020, KAL-CSV-021, KAL-CSV-022, KAL-CSV-023, KAL-CSV-024, KAL-CSV-025, KAL-CSV-026, KAL-CSV-027, KAL-CSV-028, KAL-CSV-029, KAL-CSV-030, KAL-CSV-031, KAL-CSV-032, KAL-CSV-033, KAL-CSV-034, KAL-CSV-035, KAL-CSV-036, KAL-CSV-037, KAL-CSV-038, KAL-CSV-039, KAL-CSV-040, KAL-CSV-041, KAL-CSV-042, KAL-CSV-043, KAL-TRF-002, KAL-TRF-004, KAL-RUL-002, KAL-SEC-004, KAL-UIX-001, KAL-UIX-002, KAL-UIX-013. Related behaviour that an import must keep: KAL-ACC-010 (an imported own-account transfer lowers the source balance), KAL-PID-006 (imported rows match payee identities), KAL-PLN-032 and KAL-PLN-033 (an import settles planned payments and moves subscriptions on)

**End-to-end tests:** `tests/e2e/test_csv_import.py`, `tests/e2e/test_import_format_first.py`, `tests/e2e/test_import_history_visible.py`, `tests/e2e/test_import_leave_guard.py`, `tests/e2e/test_import_link_to_saved_mappings.py`, `tests/e2e/test_import_remember_default.py`, `tests/e2e/test_import_step_reclick.py`, `tests/e2e/test_transfer_detection.py`, `tests/e2e/test_transfer_section_layout.py`, `tests/e2e/test_rules.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_button_press_feedback.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_setup_wizard.py`

## Overlaps {#overlaps}

- No screen to merge: /import is the only page in this group.
- /import and /accounts both load AccountService.list_with_activity and both show last activity; the 'no activity first, then oldest' sort key is written twice (src/kaleta/views/import_view/coverage_section.py:39 and src/kaleta/views/accounts.py:34). One service order or one shared client component would serve both.
- /import and Settings, Import (the SPA panel in web/src/screens/settings/import/, over PUT and DELETE /import-rules/{id}) both write import rules by different routes: the page upserts by pattern, the settings tab updates by id and can rename a pattern to one that already exists, because ImportRuleService.update has no duplicate check (src/kaleta/services/import_rule_service.py:85-107).
- Pairing two rows as a transfer is done two ways: /import calls accept_transfer_pair with the user's amount tolerance (page.py:769), while /transactions (src/kaleta/views/transactions/page.py, _pair_selected) and POST /transfer-pairs call pair_selected_as_transfer with the default 0.01 (src/kaleta/services/transaction_service.py:641-668). The same pair can be accepted on one screen and refused on the other.
- The test for a rule's saved mapping being worth applying is implemented twice, in src/kaleta/views/import_view/page.py:442-445 and src/kaleta/services/import_pipeline.py:77, 431 (the row already notes this).
