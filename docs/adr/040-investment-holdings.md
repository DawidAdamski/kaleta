---
adr_id: "040"
title: "Investment Holdings: Purchases, Hand-Entered Valuations, a Net-Worth Bucket"
status: accepted
---

# ADR-40: Investment Holdings — Purchases, Hand-Entered Valuations, a Net-Worth Bucket

- **Context**: Net worth counted accounts and physical assets (`Asset`)
  only. Money in ETFs, stocks, funds or bonds had nowhere to live: users
  either left it out, so net worth read too low, or faked it as an
  account and lost units, cost and gain (GitHub issue #15, KAL-INV-001..004).
  The owner confirmed the shape of the feature on 2026-12-10 (plan
  `investment-tracking`).

- **Decision**:
  - **Three tables per family.** `holdings` holds the instrument: name,
    symbol, kind (ETF, stock, bond, fund, other), currency, note, archived.
    `holding_purchases` holds one lot per row: date, units
    `Numeric(20,8)`, unit price `Numeric(18,6)`. `holding_valuations`
    holds the price of one unit on a day, unique per holding and day.
  - **Cost basis comes from purchases.** It is the sum of
    `units × unit_price` over the purchases up to a day, and units held are
    the sum of their units (`HoldingPosition`).
  - **Prices are entered by hand and kept as history.** The unit price on
    a day is the latest valuation up to that day, or the last purchase
    price when there is no valuation yet. Value is units held × that
    price, rounded to the grosz. Because the history is kept, the monthly
    net-worth line prices each holding at each month end, and a holding
    enters the line in the month it was bought, not as a jump today.
  - **Net worth gets a fourth bucket.** Holdings that are not archived are
    added to `total_assets`, converted to the default currency the same
    way accounts are, and an unknown rate sets `has_unknown_rates`. They
    appear as a fourth segment of the balance-sheet bar only when there
    are any, so the KAL-INV-005 bar is unchanged without holdings.
    Archived means "I no longer hold this": the holding stays on the page
    for its history and leaves net worth.
  - **A contribution is a link from a purchase to one outflow row.**
    `holding_purchases.transaction_id` is unique and `SET NULL` on delete.
    The row must be an expense, or an outgoing transfer leg with no
    incoming leg on another tracked account. A transfer that landed on a
    tracked account (a brokerage cash account kept in Kaleta) is refused:
    that money is already counted as the account's cash, and linking the
    transfer would count it a second time as the holding. The user links
    the row that left the brokerage account instead.
  - **The link is the categorisation.** A linked row reads "Investment
    contribution" in the ledger and `investment_contribution: true` in the
    API. It is a column property (an `EXISTS` on the purchase) rather than
    a stored column. No category is assigned, because a contribution is
    not spending.
  - **Encryption follows ADR-35.** Name, symbol and note are
    `EncryptedText`. Units, prices, dates, currency and kind stay plaintext
    so SQL can sum and sort them, as amounts do everywhere else.

- **Rejected alternatives**:
  - *One row per holding with average cost and current price.* This
    cannot price a past month, so the net-worth history would jump, and
    a correction would mean re-deriving the average by hand.
  - *A brokerage `AccountType` holding units.* Accounts hold money and
    their balance is derived from the ledger (ADR-37). Units and prices
    are not ledger rows.
  - *Putting contributions under an expense category.* Reports would
    count them as spending.
  - *A market-data feed.* Out of scope for now: prices are entered by
    hand, and a feed is a later decision of its own.

- **Consequences**:
  - Selling, realised gains, dividends, fees and Polish capital-gains tax
    (Belka) are not modelled yet. A sale is entered by editing or deleting
    purchases until a follow-up plan adds it.
  - Contribution rows keep their current treatment in spending and
    cash-flow reports.
  - Every loaded `Transaction` carries one correlated `EXISTS` on an
    indexed unique column.
  - The family backup, the example-data wipe and the duplicate merge carry
    the new tables and the link. A merged duplicate hands its purchase link
    to the keeper, as it does `gift_id`.

- **Plans**: [`investment-tracking`](../plans/archive/investment-tracking.md).
