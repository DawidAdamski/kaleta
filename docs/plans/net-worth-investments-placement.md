---
plan_id: net-worth-investments-placement
title: Net Worth investments list stops stretching the hero row
area: net-worth
effort: small
status: draft
roadmap_ref: ../roadmap.md
---

# Net Worth investments list stops stretching the hero row

## Intent

Artboard `3b` puts a short Physical assets table beside the hero (headline,
deltas, proportional bar). The Investments list was added later
(commit 575e2674) into the same right-hand card. With 13 holdings the card
runs to ~800 px and the left column — hero plus bar, ~250 px — leaves a
large empty area before the chart starts.

## Scope

- Move `_investments_section` out of the hero row: into its own card below
  the chart, beside or within the assets/liabilities two-column split that
  `3b` already has, following the artboard's card and row styles.
- The hero row keeps only what `3b` draws there: hero on the left, Physical
  assets on the right.
- Not in scope: the chart's behaviour (plan
  `net-worth-chart-negative-liabilities`); the investments page itself.

## Acceptance criteria

- `uv run pytest tests/e2e -q -k "net_worth"`
- `grep -q "KAL-DSH-014" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `uv run python scripts/restyle_fidelity.py check 3b`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-DSH-014: Given 13 investment holdings, when I open Net Worth, then the
  investments are listed below the chart and the hero row holds only the
  headline and physical assets.

## Touchpoints

- `src/kaleta/views/net_worth.py` (`register` layout, `_investments_section`)
- `docs/design/restyle/artboards/3b.html` (read whole first, §12)
- `docs/design/restyle/fidelity/3b.md` (written by the critic, not by hand)
- `docs/bdd.md`

## Open questions

- `3b` has no investments block: the critic will flag the new card. Record
  it as a `deviation` with the reason (feature postdates the artboard).

## Implementation notes

## Implementation (filled by plan-archiver)
