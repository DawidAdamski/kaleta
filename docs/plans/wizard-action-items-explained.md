---
plan_id: wizard-action-items-explained
title: The financial wizard lists what needs attention and says why
area: wizard
effort: medium
status: draft
roadmap_ref: ../roadmap.md
---

# The financial wizard lists what needs attention and says why

## Intent

The dashboard's Needs attention banner lists items (a fund below target,
renewals due, possible subscriptions, logos missing) and its button is
"Open financial wizard". The wizard page (`views/wizard.py`) shows one
mentor suggestion, Setup and Routines, but not the items from the banner.
The user clicks through and cannot find what the banner was about, or why.

Every `ActionItem` already carries a `body_key` with the explanation
(`wizard_actions.*_body` in i18n) and an `href`; nothing renders the body
today.

## Scope

- A "Needs attention" section at the top of the wizard page, above
  Suggested next: the same items `WizardActionService.get_action_items()`
  returns (after `drop_dismissed`), grouped by `section`, each row with its
  severity icon, title, **body text** (the why) and an action link to its
  `href`.
- The dashboard banner's button goes to that section (`/wizard#attention`
  or equivalent anchor).
- Many items of one kind collapse into one row with a count and an
  expandable list (e.g. "11 subscription renewals are due" → names), so the
  section is not a wall of rows.
- Empty state: the section is hidden when there are no items.
- Not in scope: why the renewals are raised in the first place (plan
  `subscription-charge-matching`); changing which items exist; the phone
  card on the dashboard.

## Acceptance criteria

- `uv run pytest tests/e2e -q -k "wizard_attention"`
- `grep -q "KAL-WAC-006" docs/bdd.md`
- `grep -q "KAL-WAC-007" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `uv run python scripts/restyle_fidelity.py check 3d`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-WAC-006: Given a safety fund below target, when I open the financial
  wizard from the dashboard banner, then I see "Needs attention" with that
  item, a sentence saying why, and a link to the fund.
- KAL-WAC-007: Given three subscription renewals due, when I open the
  wizard, then they show as one row with a count that expands to their
  names.

## Touchpoints

- `src/kaleta/views/wizard.py`
- `src/kaleta/views/dashboard_widgets/wizard_actions.py` (button target)
- `src/kaleta/i18n/en.json`, `pl.json` (bodies exist; group-row keys new)
- `docs/bdd.md`
- Artboard `docs/design/restyle/artboards/3d.html` (the wizard; read it
  whole first, §12). It has no attention section: record the new section
  as a `deviation` with its reason in the critic's report.

## Open questions

- Grouping threshold: collapse a kind when it has 3 or more items?
  Proposed: yes.

## Implementation notes

## Implementation (filled by plan-archiver)
