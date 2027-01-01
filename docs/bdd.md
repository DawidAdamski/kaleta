# Kaleta — BDD Scenarios (Gherkin)

All scenarios run against a live Kaleta instance at `http://localhost:8080`.
The app must be started before the scenario suite runs.
Each scenario uses a fresh isolated database (see `tests/e2e/conftest.py`).

Scenarios are organised around the **user workflows** Kaleta exists to
support — the rhythm of actually running one's personal finances — rather
than around UI pages:

| Workflow | Cadence | What the user is doing |
|---|---|---|
| 1. Set up the ledger | once / rarely | institutions, accounts, categories, tags, payees |
| 2. Capture transactions | daily / weekly / monthly | manual entry, splits, CSV import, transfer recognition, auto-categorisation |
| 3. Monthly cycle | monthly | close last month, plan next month, compare, recurring payments, subscriptions |
| 4. Annual cycle | yearly | annual review, irregular expenses fund, gift planning |
| 5. Funds and goals | ongoing | sinking funds (skarbonki), emergency and security reserves |
| 6. Insight | ongoing | forecast, credit, debts, investments, AI summaries |
| 7. Platform | — | authentication, data safety, public API |

Scenario tags:

- `@automated` — implemented and covered by an e2e/integration test
  (enforced by `scripts/spec_coverage.py` in CI).
- `@manual` — implemented, verified by hand.
- `@planned` — **specified but not yet implemented**; these scenarios
  are the product backlog in executable form. When a planned feature
  ships, retag its scenarios `@automated`/`@manual` and add tests.


---

# Workflow 1 — Set up the ledger

Run rarely: shape the ledger so daily capture is effortless later.

## Feature: Initial Setup Wizard

The Setup section of the Financial Wizard (`/wizard`, artboard `3d`): four
done-cards and the one suggestion above them. These scenarios once described a
step-by-step Setup page with a zero-based budget, which was never built; they
were rewritten to what the hub does (plan `spa-planning-wave-b`).

```gherkin
Feature: Initial Setup Wizard
  As a new user
  I want to see what is still missing before the ledger adds up
  So that I can start tracking my full financial picture from day one

  KAL-SET-001 @automated
  Scenario: A fresh ledger opens the Setup section with all four steps pending
    Given the ledger has no institution, account, category or transaction
    When I open the Financial Wizard
    Then the Setup section is open
    And the steps "Institutions", "Accounts", "Categories" and "First import" are pending

  KAL-SET-002 @automated
  Scenario: A finished setup keeps the section closed
    Given the ledger has an institution, an account, an expense and an income category and a transaction
    When I open the Financial Wizard
    Then the Setup section is closed and says "All four done"
    And the eyebrow says "Setup complete"

  KAL-SET-003 @automated
  Scenario: The institution step counts the institutions and leads to them
    Given I have added an institution
    When I open the Financial Wizard
    Then the "Institutions" step is done and counts the institutions
    And its "Edit" leads to the institutions page

  KAL-SET-004 @automated
  Scenario: The account step counts the accounts and leads to them
    Given I have added an account
    When I open the Financial Wizard
    Then the "Accounts" step is done and counts the accounts
    And its "Edit" leads to the accounts page

  KAL-SET-005 @automated
  Scenario: Categories are done only with an expense and an income category
    Given I have expense categories but no income category
    When I open the Financial Wizard
    Then the "Categories" step is pending
    When I add an income category
    Then the "Categories" step is done and reads "1 expense · 1 income"

  KAL-SET-006 @automated
  Scenario: The import step counts the transactions and offers more
    Given the ledger has transactions
    When I open the Financial Wizard
    Then the "First import" step is done, counts the transactions and offers "Import more"

  KAL-SET-007 @automated
  Scenario: My choice to open or close the section is kept
    Given the Setup section is open
    When I close it
    And I open the Financial Wizard again in the same browser
    Then the Setup section is closed

  KAL-SET-008 @automated
  Scenario: The suggestion waits until setup is done
    Given a step of setup is pending
    And there are more than 5 transactions without a category
    When I open the Financial Wizard
    Then no suggestion is shown
    When setup is done
    Then "Suggested next" shows "Un-categorised transactions"

  KAL-SET-009 @automated
  Scenario: Dismissing a suggestion shows the next one
    Given two suggestions are waiting
    When I dismiss the first one
    Then the second one is shown
    And the dashboard's "Needs attention" no longer lists the first one in this browser

  KAL-SET-010 @automated
  Scenario: The eyebrow counts only the suggestions still waiting
    Given two suggestions, one of them dismissed in this browser
    When I open the Financial Wizard
    Then the eyebrow says "Setup complete · 1 suggestion waiting"

  KAL-SET-011 @automated
  Scenario: Every routine opens its page
    When I open the Financial Wizard
    Then the Routines list 14 routines, each with "Open"
    And "Pay yourself a salary" opens the salary page

  KAL-SET-012 @automated
  Scenario: Setup resumes where it stopped
    Given I added an institution and an account but no category
    When I open the Financial Wizard
    Then the "Institutions" and "Accounts" steps are done
    And the "Categories" step is pending and says what it is for
```

## Feature: Onboarding Wizard

```gherkin
Feature: Onboarding Wizard
  As a new user
  I want to be guided through initial setup
  So that I can start tracking finances quickly

  KAL-ONB-001 @automated
  Scenario: Wizard shows incomplete steps for a fresh database
    Given the database is empty
    And I am on the Financial Wizard page
    Then I see the "Setup" section
    And step "Institutions" is marked as pending
    And step "Accounts" is marked as pending
    And step "Categories" is marked as pending
    And step "First import" is marked as pending

  KAL-ONB-002 @automated
  Scenario: Wizard marks steps as done as data is added
    Given I have added an institution and an account
    And I am on the Financial Wizard page
    Then step "Institutions" is marked as done
    And step "Accounts" is marked as done
    And step "Categories" is marked as pending
```

## Feature: Institution Management

```gherkin
Feature: Institution Management
  As a user
  I want to manage financial institutions
  So that I can organise my accounts by the bank or provider they belong to

  KAL-INS-001 @automated
  Scenario: Add a new institution
    Given I am on the Institutions page
    When I click "Add Institution"
    And I fill in "Name" with "PKO Bank Polski"
    And I select type "Bank"
    And I click "Save"
    Then I see "PKO Bank Polski" in the institutions list

  KAL-INS-002 @automated
  Scenario: Add an institution with optional fields
    Given I am on the Institutions page
    When I click "Add Institution"
    And I fill in "Name" with "mBank"
    And I select type "Bank"
    And I fill in "Website" with "https://www.mbank.pl"
    And I fill in "Description" with "Main everyday account"
    And I pick a colour
    And I click "Save"
    Then I see "mBank" in the institutions list

  KAL-INS-003 @automated
  Scenario: Edit an existing institution
    Given there is an institution "PKO Bank Polski"
    And I am on the Institutions page
    When I click the edit button for "PKO Bank Polski"
    And I change "Name" to "PKO BP"
    And I click "Save"
    Then I see "PKO BP" in the institutions list
    And I do not see "PKO Bank Polski"

  KAL-INS-004 @automated
  Scenario: Delete an institution with no linked accounts
    Given there is an institution "Old Bank" with no accounts
    And I am on the Institutions page
    When I click the delete button for "Old Bank"
    And I confirm deletion
    Then "Old Bank" is no longer in the institutions list

  KAL-INS-005 @automated
  Scenario: Delete an institution that has linked accounts
    Given there is an institution "PKO BP" with at least one linked account
    And I am on the Institutions page
    When I click the delete button for "PKO BP"
    And I confirm deletion
    Then "PKO BP" is no longer in the institutions list
    And the previously linked accounts still exist without an institution reference

  KAL-INS-006 @automated
  Scenario: Cannot add an institution without a name
    Given I am on the Institutions page
    When I click "Add Institution"
    And I leave "Name" empty
    And I click "Save"
    Then I see a validation error
    And no institution is created

  KAL-INS-007 @automated
  Scenario: Cannot add two institutions with the same name
    Given there is an institution "mBank"
    And I am on the Institutions page
    When I try to add another institution named "mBank"
    Then I see a duplicate name error
    And only one "mBank" entry exists in the list

  KAL-INS-008 @automated
  Scenario: Institution type defaults to Bank
    Given I am on the Institutions page
    When I click "Add Institution"
    Then the "Type" field defaults to "Bank"

  KAL-INS-009 @automated
  Scenario: Upload a logo when adding an institution
    Given I am on the Institutions page
    When I click "Add Institution"
    And I fill in "Name" with "Revolut"
    And I upload a PNG image as the logo
    Then I see a preview of the uploaded logo
    And after saving, the institution "Revolut" shows its logo in the list

  KAL-INS-010 @automated
  Scenario: An institution logo is stored in the database and outlives a restart
    Given an institution "Revolut" with an uploaded logo
    When the application is restarted and its session storage is gone
    Then the logo is still served for "Revolut"
    And its bytes come from the database, not a file on disk

  KAL-INS-011 @automated
  Scenario: Replace and remove an institution's logo
    Given an institution "Revolut" with an uploaded logo
    And I am on the Institutions page
    When I click the edit button for "Revolut"
    And I upload another image as the logo
    And I click "Save"
    Then the list shows the new logo at once
    When I edit "Revolut" again, remove the logo and save
    Then the list shows the first letter of its name instead

  KAL-INS-012 @automated
  Scenario: A file that cannot be a logo is refused before it is sent
    Given I am on the Institutions page
    When I click "Add Institution"
    And I choose a text file as the logo
    Then I see at the logo which formats can be used
    When I choose an image larger than 2 MB
    Then I see at the logo that the limit is 2 MB

  KAL-INS-013 @automated
  Scenario: A logo refused by the server does not lose the institution
    Given I am on the Institutions page
    When I add "Revolut" with a file that is an image only by its name
    Then "Revolut" is saved without a logo
    And the form stays open on it, with the refusal at the logo
    When I choose a real image and click "Save"
    Then there is one "Revolut", with its logo

  KAL-INS-014 @automated
  Scenario: An institution without a colour looks the same in the list and in its form
    Given there is an institution "Plain Bank" without a colour
    When I am on the Institutions page
    Then its letter stands on blue
    And its edit form shows that blue
```

## Feature: Account Management

```gherkin
Feature: Account Management
  As a user
  I want to manage my bank accounts
  So that I can track money across multiple accounts

  KAL-ACC-001 @automated
  Scenario: Add a new account
    Given I am on the Accounts page
    When I click "Add Account"
    And I fill in "Name" with "PKO Main"
    And I fill in "Currency" with "PLN"
    And I click "Save"
    Then I see "PKO Main" in the accounts list

  KAL-ACC-002 @automated
  Scenario: Edit an existing account
    Given there is an account "PKO Main"
    And I am on the Accounts page
    When I click the edit button for "PKO Main"
    And I change "Name" to "PKO Personal"
    And I click "Save"
    Then I see "PKO Personal" in the accounts list
    And I do not see "PKO Main"

  KAL-ACC-003 @automated
  Scenario: Delete an account
    Given there is an account "Old Account"
    And I am on the Accounts page
    When I click the delete button for "Old Account"
    And I confirm deletion
    Then I do not see "Old Account" in the accounts list

  KAL-ACC-004 @automated
  Scenario: Cannot add account without a name
    Given I am on the Accounts page
    When I click "Add Account"
    And I leave "Name" empty
    And I click "Save"
    Then I see a validation error
    And the account is not created

  KAL-ACC-005 @automated
  Scenario: Balance follows income and expenses
    Given an account "PKO Main" opened with balance 1000.00
    When I add an expense of 200.00 and an income of 50.00 to it
    Then "PKO Main" shows balance 850.00

  KAL-ACC-006 @automated
  Scenario: A transfer moves both balances
    Given "PKO Main" with balance 1000.00 and "Oszczędności" with balance 0.00
    When I transfer 500.00 from "PKO Main" to "Oszczędności"
    Then "PKO Main" shows 500.00 and "Oszczędności" shows 500.00

  KAL-ACC-007 @automated
  Scenario: Editing or deleting a transaction moves the balance back
    Given "PKO Main" opened with 1000.00 and an expense of 200.00
    When I change the expense to 150.00
    Then "PKO Main" shows 850.00
    When I delete the expense
    Then "PKO Main" shows 1000.00

  KAL-ACC-008 @automated
  Scenario: Setting the current balance by hand
    Given "PKO Main" shows 850.00
    When I edit the account and set its balance to 900.00
    Then "PKO Main" shows 900.00
    And a later expense of 100.00 leaves it at 800.00

  KAL-ACC-009 @automated
  Scenario: Upgrading keeps every balance the user saw
    Given a database from before this change where "PKO Main" shows 1234.56
    When the app migrates it
    Then "PKO Main" still shows 1234.56

  KAL-ACC-010 @automated
  Scenario: An imported own-account transfer lowers the source balance
    Given "PKO Main" is at 1000.00 and "Oszczędności" is a registered own account
    When I import an mBank row of -300.00 to "Oszczędności"'s account number
    Then "PKO Main" shows 700.00

  KAL-ACC-011 @automated
  Scenario: The active "group by" option is visibly selected
    Given I am on the Accounts page grouping by type
    When I look at the "group by" control
    Then the selected option is filled with ink, so it stands out
      from the option I did not pick

  KAL-ACC-012 @automated
  Scenario: A transaction added while the form is open still counts
    Given "PKO Main" shows 1000.00 and I am editing it
    When an expense of 50.00 is added to it somewhere else
    And I change its name, leave the balance as it is and save
    Then it shows 950.00

  KAL-ACC-013 @automated
  Scenario: The grouping and the folded groups are kept in this browser
    Given I folded the group "Cash" on the Accounts page
    And I chose to group by institution
    When I open the page again
    Then the accounts are grouped by institution
    And "Cash" is still folded when I group by type

  KAL-ACC-014 @automated
  Scenario: The accounts to look at come first in a group
    Given a group with an account without transactions, one last used in
      January and one last used in June
    When I open the Accounts page
    Then the account without transactions comes first, then the one used in
      January, then the one used in June

  KAL-ACC-015 @automated
  Scenario: An amount is read as it was written, or refused
    Given I am adding an account
    When I type the balance "1.234,50"
    Then the account is saved with 1234.50
    When I type the balance "1 234.50" or "1234,5"
    Then it is saved with the same 1234.50
    When I type "1,234" with Kaleta in English, which may mean two amounts
    Then the balance says to write a number, and nothing is saved
```

## Feature: Category Management

```gherkin
Feature: Category Management
  As a user
  I want to organise transactions into categories
  So that I can analyse my spending

  KAL-CAT-001 @automated
  Scenario: Add a root expense category
    Given I am on the Categories page
    When I click "Add Category" in the Expense section
    And I fill in "Name" with "Food"
    And I click "Save"
    Then I see "Food" in the expense categories list

  KAL-CAT-002 @automated
  Scenario: Add a subcategory under an existing parent
    Given there is an expense category "Food"
    And I am on the Categories page
    When I click "Add Category" in the Expense section
    And I fill in "Name" with "Groceries"
    And I select "Food" as the parent
    And I click "Save"
    Then I see "Food → Groceries" in the expense categories list

  KAL-CAT-003 @automated
  Scenario: Edit a category name
    Given there is an expense category "Food"
    And I am on the Categories page
    When I click the edit button for "Food"
    And I change "Name" to "Groceries & Food"
    And I click "Save"
    Then I see "Groceries & Food" in the expense categories list
    And I do not see "Food" as a root category

  KAL-CAT-004 @automated
  Scenario: Edit a category moves it to a different parent
    Given there is an expense category "Food"
    And there is an expense category "Shopping"
    And there is a subcategory "Groceries" under "Food"
    And I am on the Categories page
    When I click the edit button for "Food → Groceries"
    And I select "Shopping" as the parent
    And I click "Save"
    Then I see "Shopping → Groceries" in the expense categories list
    And I do not see "Food → Groceries"
    And all transactions previously in "Food → Groceries" are now in "Shopping → Groceries"

  KAL-CAT-005 @automated
  Scenario: Promote a subcategory to root
    Given there is an expense category "Food"
    And there is a subcategory "Groceries" under "Food"
    And I am on the Categories page
    When I click the edit button for "Food → Groceries"
    And I clear the parent field
    And I click "Save"
    Then I see "Groceries" as a root expense category
    And all transactions previously in "Food → Groceries" remain linked to "Groceries"

  KAL-CAT-006 @automated
  Scenario: Delete a leaf category with no transactions
    Given there is an expense category "Food"
    And there is a subcategory "Snacks" under "Food" with no transactions
    And I am on the Categories page
    When I click the delete button for "Food → Snacks"
    And I confirm deletion
    Then "Snacks" is no longer in the categories list

  KAL-CAT-007 @automated
  Scenario: Delete a category that has transactions
    Given there is an expense category "Food" with linked transactions
    And I am on the Categories page
    When I click the delete button for "Food"
    Then I am told that its budgets and categorisation rules will also be deleted
    And that the transactions stay without a category
    And when I confirm deletion
    Then "Food" is no longer in the categories list
    And the previously linked transactions still exist with no category

  KAL-CAT-008 @automated
  Scenario: Delete a parent category also removes its children
    Given there is an expense category "Food"
    And there is a subcategory "Groceries" under "Food"
    And I am on the Categories page
    When I click the delete button for "Food"
    And I confirm deletion
    Then "Food" is no longer in the categories list
    And "Groceries" is no longer in the categories list

  KAL-CAT-009 @automated
  Scenario: Two subcategories with the same name under different parents
    Given there is an expense category "Food"
    And there is an expense category "Transport"
    And I am on the Categories page
    When I add subcategory "Other" under "Food"
    And I add subcategory "Other" under "Transport"
    Then I see "Food → Other" in the categories list
    And I see "Transport → Other" in the categories list

  KAL-CAT-010 @automated
  Scenario: Cannot add two root categories with the same name
    Given there is an expense category "Food"
    And I am on the Categories page
    When I try to add another expense category named "Food" without a parent
    Then I see a duplicate name error

  KAL-CAT-011 @automated
  Scenario: Categories page renders the subscription category tree
    Given I have opened the Subscriptions page, which files its purpose children
    When I open the Categories page
    Then I see "Subscriptions" in the expense categories list
    And I see "Streaming" as a subcategory under "Subscriptions"
    And I see "Other" as a subcategory under "Subscriptions"
    And the retired "Monthly" subcategory is gone

  KAL-CAT-012 @automated
  Scenario: Same root category name allowed once per type
    Given there is an expense category "Nieprzypisane"
    And I am on the Categories page
    When I add an income category named "Nieprzypisane" without a parent
    Then I see "Nieprzypisane" in the income categories list
    And I see "Nieprzypisane" in the expense categories list

  KAL-CAT-013 @automated
  Scenario: Adding a subcategory keeps it under its parent
    Given I am on the Categories page
    And the Add dialog's last-used type differs from the parent's type
    When I click "Add subcategory" on a category and save the new name
    Then the new category appears as a subcategory of that parent
    And it is not created as a top-level root

  KAL-CAT-014 @automated
  Scenario: The Subscriptions root category cannot be deleted
    Given the Subscriptions root category exists with its subtree
    When I try to delete the Subscriptions root
    Then the deletion is refused with a clear message
    And the root and its subtree are unchanged
    And an ordinary category can still be deleted
    # The Categories view also hides the delete button on that root.

  KAL-CAT-015 @automated
  Scenario: The tree keeps two levels and one type per branch
    Given there is an expense category "Food" with the subcategory "Groceries"
    And there is an expense category "Shopping"
    When I try to move "Food" under "Shopping", or anything under "Groceries"
    Then the form says at "Parent category" why it cannot be done
    And when I try to make "Food" an income category
    Then the form says at "Type" that its subcategories have the other type
    And the tree is unchanged

  KAL-CAT-016 @automated
  Scenario: A tree from before that rule can be read and put right
    Given "Bread" is under "Groceries", which is under "Food"
    And "Lost" is its own parent
    When I open the Categories page
    Then I see all of them, each once
    And I can rename, move and delete them

  KAL-CAT-017 @automated
  Scenario: Two members change the tree at the same moment
    Given there are expense categories "Jedzenie" and "Dom"
    When one member moves "Jedzenie" under "Dom" while another moves "Dom" under "Jedzenie"
    Then one of the moves is refused
    And neither category is lost

  KAL-CAT-018 @automated
  Scenario: The Subscriptions root stays an expense category at the top level
    Given the Subscriptions root category exists
    When I edit it on the Categories page
    Then I cannot choose a parent or the type "Income"
    And a category that holds it, from older data, cannot be deleted
```

## Feature: Category templates

Instead of building a category tree by hand, pick what describes your life —
single, family, a company, a car, your own home — and Kaleta builds the matching
categories, merging several picks into one tree.

```gherkin
Feature: Category templates
  As a new user
  I want to build my categories from templates that describe my life
  So that I do not start from an empty tree

  KAL-CTP-001 @automated
  Scenario: Applying a template creates its categories
    Given an empty category tree
    When I apply the "Single" template
    Then its parent categories and their children appear in the tree

  KAL-CTP-002 @automated
  Scenario: Combining templates merges a shared parent
    Given an empty category tree
    When I apply the "Single" and "Family with children" templates
    Then "Codzienne życie" appears once, holding the children of both

  KAL-CTP-003 @automated
  Scenario: Applying a template twice adds nothing
    Given I have applied the "Single" template
    When I apply it again
    Then no categories are added

  KAL-CTP-004 @automated
  Scenario: A repeatable template makes one subtree per copy
    Given an empty category tree
    When I apply the "Car" template for "Skoda" and for "Toyota"
    Then there is a "Samochód: Skoda" and a "Samochód: Toyota", each with the car children

  KAL-CTP-005 @automated
  Scenario: The company template seeds business subscription purposes
    Given an empty category tree
    When I apply the "Company" template
    Then the Subscriptions tree gains Hosting, Business software, Accounting and Marketing
    And applying it for a second company does not duplicate them

  KAL-CTP-006 @automated
  Scenario: Preview shows what would be added without changing anything
    Given an empty category tree
    When I preview the "Single" template
    Then it lists the categories that would be added and writes nothing

  KAL-CTP-007 @automated
  Scenario: Build the tree from the template picker on the Categories page
    Given I am on the Categories page
    When I open the template picker, tick "Single", preview and apply
    Then the categories from the Single template appear in the tree

  KAL-CTP-008 @automated
  Scenario: Templates are in the language of my pages
    Given my pages are in Polish
    When I apply the "Car" template for "Skoda"
    Then the tree has "Samochód: Skoda"

  KAL-CTP-009 @automated
  Scenario: A selection is applied as a whole or not at all
    Given I am on the Categories page
    When I ask for a preview with no template ticked
    Then I am told to tick at least one
    And when applying a template fails half-way
    Then no category of it is added
```

## Feature: Tag Management

```gherkin
Feature: Tag Management
  As a user
  I want to create, edit, and remove tags
  So that I can label transactions with cross-cutting topics (e.g. "vacation", "business")

  KAL-TAG-001 @automated
  Scenario: Add a tag
    Given I am on the Tags page
    When I click "Add Tag"
    And I fill in "Name" with "Vacation"
    And I pick a colour
    And I click "Save"
    Then I see "Vacation" in the tags list

  KAL-TAG-002 @automated
  Scenario: Add a tag with all optional fields
    Given I am on the Tags page
    When I click "Add Tag"
    And I fill in "Name" with "Business"
    And I fill in "Description" with "Work-related expenses"
    And I fill in "Icon" with "work"
    And I pick a colour
    And I click "Save"
    Then I see "Business" in the tags list with the correct colour and icon

  KAL-TAG-003 @automated
  Scenario: Edit a tag name
    Given there is a tag "Vacation"
    And I am on the Tags page
    When I click the edit button for "Vacation"
    And I change "Name" to "Holiday"
    And I click "Save"
    Then I see "Holiday" in the tags list
    And I do not see "Vacation"

  KAL-TAG-004 @automated
  Scenario: Edit tag colour and description
    Given there is a tag "Business"
    And I am on the Tags page
    When I click the edit button for "Business"
    And I change the colour
    And I change "Description" to "All business travel"
    And I click "Save"
    Then the tag "Business" shows the updated colour and description

  KAL-TAG-005 @automated
  Scenario: Delete a tag
    Given there is a tag "OldTag"
    And I am on the Tags page
    When I click the delete button for "OldTag"
    And I confirm deletion
    Then "OldTag" is no longer in the tags list

  KAL-TAG-006 @automated
  Scenario: Deleting a tag does not delete linked transactions
    Given there is a tag "Vacation"
    And there are transactions tagged with "Vacation"
    And I am on the Tags page
    When I click the delete button for "Vacation"
    And I confirm deletion
    Then "Vacation" is no longer in the tags list
    And the previously tagged transactions still exist without that tag

  KAL-TAG-007 @automated
  Scenario: Cannot add two tags with the same name
    Given there is a tag "Vacation"
    And I am on the Tags page
    When I try to add another tag named "Vacation"
    Then I see a duplicate name error
    And only one "Vacation" entry exists in the list

  KAL-TAG-008 @automated
  Scenario: Cannot add a tag without a name
    Given I am on the Tags page
    When I click "Add Tag"
    And I leave "Name" empty
    And I click "Save"
    Then I see a validation error
    And no tag is created

  KAL-TAG-009 @automated
  Scenario: A tag without a colour looks the same everywhere
    Given there is a tag "Online" without a colour
    When I am on the Tags page
    Then the card of "Online" is blue, "#42A5F5"
    And its form starts with "#42A5F5"
    And its chip in the ledger has the same colour
```

## Feature: Payee Management

```gherkin
Feature: Payee Management
  As a user
  I want to manage payees with full contact details and merge duplicates
  So that I can keep my payee list clean and enriched with useful information

  KAL-PAY-001 @automated
  Scenario: Add a payee with name only
    Given I am on the Payees page
    When I click "Add Payee"
    And I fill in "Name" with "Biedronka"
    And I click "Save"
    Then I see "Biedronka" in the payees list

  KAL-PAY-002 @automated
  Scenario: Add a payee with all contact fields
    Given I am on the Payees page
    When I click "Add Payee"
    And I fill in "Name" with "ORLEN SA"
    And I fill in "Website" with "https://www.orlen.pl"
    And I fill in "Address" with "ul. Chemików 7"
    And I fill in "City" with "Płock"
    And I fill in "Country" with "Poland"
    And I fill in "Email" with "kontakt@orlen.pl"
    And I fill in "Phone" with "+48 800 080 080"
    And I fill in "Notes" with "Main fuel supplier"
    And I click "Save"
    Then I see "ORLEN SA" in the payees list
    When I open the detail view for "ORLEN SA"
    Then I see all the filled-in contact fields

  KAL-PAY-003 @automated
  Scenario: Edit a payee name
    Given there is a payee "BIEDRONKA SP Z OO"
    And I am on the Payees page
    When I click the edit button for "BIEDRONKA SP Z OO"
    And I change "Name" to "Biedronka"
    And I click "Save"
    Then I see "Biedronka" in the payees list

  KAL-PAY-004 @automated
  Scenario: Edit payee contact details
    Given there is a payee "Biedronka" with no contact details
    And I am on the Payees page
    When I click the edit button for "Biedronka"
    And I fill in "Address" with "ul. Różana 1"
    And I fill in "City" with "Inowrocław"
    And I fill in "Website" with "https://www.biedronka.pl"
    And I click "Save"
    Then the payee "Biedronka" shows the updated address and website

  KAL-PAY-005 @automated
  Scenario: Delete a payee
    Given there is a payee "OLD PAYEE"
    And I am on the Payees page
    When I click the delete button for "OLD PAYEE"
    And I confirm deletion
    Then "OLD PAYEE" is no longer in the payees list

  KAL-PAY-006 @automated
  Scenario: Deleting a payee does not delete linked transactions
    Given there is a payee "Biedronka" with linked transactions
    And I am on the Payees page
    When I click the delete button for "Biedronka"
    And I confirm deletion
    Then "Biedronka" is no longer in the payees list
    And the previously linked transactions still exist with no payee

  KAL-PAY-007 @automated
  Scenario: Merge duplicate payees
    Given there are payees "ORLEN SA" and "ORLEN STACJA 401"
    And both have linked transactions
    And I am on the Payees page
    When I select both payees using checkboxes
    And I click "Merge"
    And I choose "ORLEN SA" as the payee to keep
    And I confirm the merge
    Then only "ORLEN SA" remains in the payees list
    And all transactions previously linked to "ORLEN STACJA 401" are now linked to "ORLEN SA"

  KAL-PAY-008 @automated
  Scenario: Merge three payees into one
    Given there are payees "ORLEN SA", "ORLEN STACJA 401", and "ORLEN STACJA 999"
    And all three have linked transactions
    And I am on the Payees page
    When I select all three payees using checkboxes
    And I click "Merge"
    And I choose "ORLEN SA" as the payee to keep
    And I confirm the merge
    Then only "ORLEN SA" remains in the payees list
    And all transactions from the merged payees are linked to "ORLEN SA"

  KAL-PAY-009 @automated
  Scenario: Cannot add a payee without a name
    Given I am on the Payees page
    When I click "Add Payee"
    And I leave "Name" empty
    And I click "Save"
    Then I see a validation error
    And no payee is created

  KAL-PAY-010 @automated
  Scenario: Cannot add two payees with the same name
    Given there is a payee "Biedronka"
    And I am on the Payees page
    When I try to add another payee named "Biedronka"
    Then I see a duplicate name error
    And only one "Biedronka" entry exists in the list

  KAL-PAY-011 @automated
  Scenario: An API client reads the payees with their counts and identities
    Given the payee "Lidl" has 2 transactions and the identities "Lidl" and "LIDL POZNAN"
    And the payee "Biedronka" has no transactions
    When an API client sends GET /api/v1/payees/
    Then "Lidl" comes with a transaction count of 2 and both identities
    And "Biedronka" comes with a transaction count of 0 and the identity "Biedronka"
    And the number of database queries does not grow with the number of payees

  KAL-PAY-012 @automated
  Scenario: An API client reads the look-alike payees and whom to keep
    Given the payee "LIDL SP. Z O.O." has no transactions
    And the payee "Lidl 1234 Warszawa" has 1 transaction
    When an API client sends GET /api/v1/payees/look-alikes
    Then the two payees come in one group with "Lidl 1234 Warszawa" as the suggested keeper
    And with as many transactions on both sides, the older payee is suggested

  KAL-PAY-013 @automated
  Scenario: Payees marked as different are not suggested again
    Given "Żabka" and "Żabka Nano" look alike
    When I say in Housekeeping that they are not the same
    Then neither page suggests merging them

  KAL-PAY-014 @automated
  Scenario: A merge with a payee that is gone does nothing
    Given I chose the payees "Lidl" and "LIDL" to merge
    And somebody deleted "LIDL" in the meantime
    When I confirm the merge
    Then I am told that something changed and nothing was merged
    And the list is read again
```

## Feature: Payee Identities

The same institution often appears under many spellings in bank exports
("LIDL SP. Z O.O.", "Lidl 1234 Warszawa"). To see who the money really
goes to, similar payees should be detected and merge suggested.

```gherkin
Feature: Payee Identities
  As a user
  I want similar payee names detected and merged
  So that I can see how much I really pay to each institution

  KAL-PID-001 @automated
  Scenario: System suggests merging similarly named payees
    Given payees "LIDL SP. Z O.O." and "Lidl 1234 Warszawa" exist
    When I open the Payees page
    Then I see a merge suggestion grouping the two payees

  KAL-PID-002 @automated
  Scenario: Accepting a merge suggestion rewrites history
    Given a merge suggestion for "LIDL SP. Z O.O." and "Lidl 1234 Warszawa"
    When I accept the suggestion and keep the name "Lidl"
    Then all transactions of both payees point to "Lidl"
    And the duplicate payees are gone

  KAL-PID-003 @automated
  Scenario: Top payees report
    Given transactions across several payees exist
    When I open the "Top payees" report
    Then I see payees ranked by total amount spent in the selected period

  KAL-PID-004 @automated
  Scenario: Add an identity to a payee inline
    Given there is a payee "Lidl sp z o o"
    When I expand its identities on the Payees page
    And I add the identity "LIDL POZNAN"
    Then the payee's identities read "Lidl sp z o o" and "LIDL POZNAN"
    And there is still a single payee "Lidl sp z o o"

  KAL-PID-005 @automated
  Scenario: A transaction under an identity's spelling attaches to that payee
    Given the payee "Lidl sp z o o" has the identity "LIDL POZNAN"
    When I save a transaction with the payee name "LIDL POZNAN"
    Then the transaction belongs to "Lidl sp z o o"
    And no payee named "LIDL POZNAN" is created

  KAL-PID-006 @automated
  Scenario: Imported rows match identities, ignoring case
    Given the payee "Lidl sp z o o" has the identity "LIDL POZNAN"
    When I import an mBank row whose counterparty is "Lidl Poznan"
    Then the imported row belongs to "Lidl sp z o o"
    And a row whose counterparty is "ROSSMANN 12" creates the payee "ROSSMANN 12"

  KAL-PID-007 @automated
  Scenario: Merging payees consolidates their identities
    Given the payee "ORLEN SA" and the payee "ORLEN STACJA 401" with the identity "PKN ORLEN 401"
    When I merge "ORLEN STACJA 401" into "ORLEN SA" in Housekeeping
    Then "ORLEN SA" has the identities "ORLEN SA", "ORLEN STACJA 401" and "PKN ORLEN 401"
    And a transaction with the payee name "PKN ORLEN 401" belongs to "ORLEN SA"

  KAL-PID-008 @automated
  Scenario: Deleting the last identity offers to delete the payee
    Given there is a payee "Kiosk Ruch" with only its own name as identity
    When I remove that identity on the Payees page
    Then I am asked whether to delete the payee "Kiosk Ruch" instead
    And confirming deletes the payee

  KAL-PID-009 @automated
  Scenario: Upgrading gives every existing payee one identity
    Given payees "Biedronka" and "ŻABKA  Poznań" exist before the identities upgrade
    When the database is upgraded
    Then "Biedronka" has exactly one identity "Biedronka"
    And "ŻABKA  Poznań" has exactly one identity "ŻABKA Poznań"

  KAL-PID-010 @automated
  Scenario: Auto-merge merges confident pairs and proposes the rest
    Given payees "Rossmann Drogeria 12" and "Rossmann Drogeria 13" (name similarity 0.95)
    And payees "Decathlon Sport 1234" and "Decathlon Sport 1987" (name similarity 0.85)
    And auto-merge is on at threshold 0.92
    When the merge scan runs
    Then "Rossmann Drogeria 13" is merged into "Rossmann Drogeria 12" with score 0.96
    And "Decathlon Sport 1234" and "Decathlon Sport 1987" stay as a proposal with score 0.88

  KAL-PID-011 @automated
  Scenario: A dismissed merge proposal is not proposed again
    Given the merge proposal "Decathlon Sport 1234" and "Decathlon Sport 1987"
    When I dismiss it
    Then the merge proposals no longer list that pair

  KAL-PID-012 @automated
  Scenario: Undo an automatic merge within 7 days
    Given "Rossmann Drogeria 13" was auto-merged into "Rossmann Drogeria 12" with its transaction
    When I undo that merge from "Recently merged" within 7 days
    Then "Rossmann Drogeria 13" exists again with its identity and its transaction
    And the next merge scan neither merges nor proposes that pair again
    And a merge older than 7 days can no longer be undone
    And neither can one whose kept payee has been merged or deleted since

  KAL-PID-013 @automated
  Scenario: A spelling belongs to one payee only
    Given the payee "Lidl sp z o o" has the identity "LIDL POZNAN"
    When I add the identity "lidl poznan" to the payee "Kaufland"
    Then I am told the spelling already belongs to "Lidl sp z o o"
    And removing the last identity of "Kaufland" is refused

  KAL-PID-014 @automated
  Scenario: Run the merge scan from Settings
    Given auto-merge is on in Settings → Features → Housekeeping at threshold 0.92
    When I click "Run merge scan now"
    Then a toast reports how many payees were merged and how many proposals remain
    And the merged pairs appear under "Recently merged" on the Housekeeping page

  KAL-PID-015 @automated
  Scenario: Merge proposals appear on the Housekeeping page
    Given two payees score at least 0.75 but are not grouped by the similar-payees detector
    When I open the Housekeeping page
    Then the "Similar payees" section lists the pair with its confidence
    And "Not the same" dismisses it for good

  KAL-PID-016 @automated
  Scenario: Every automatic merge can be undone for 7 days
    Given a merge scan merged "Rossmann 1" into "Rossmann 12"
    And "Rossmann 12" looks like "Rossmann 1234" too
    When that scan goes on, or another scan runs within 7 days
    Then "Rossmann 12" is not merged automatically
    And I can still undo the merge of "Rossmann 1"
    And two scans at the same moment record a merge once

  KAL-PID-017 @automated
  Scenario: "Not the same" survives a merge and its undo
    Given I said that "Rossmann 13" and "Rossmann 14" are not the same
    When "Rossmann 13" is merged into "Rossmann 12", by me or by a scan
    Then "Rossmann 12" and "Rossmann 14" count as not the same
    When I undo an automatic merge
    Then it is "Rossmann 13" again that is not the same as "Rossmann 14"
```

---

# Workflow 2 — Capture transactions

Daily, weekly, or monthly — whichever cadence the user keeps, entering data must be fast by hand and reliable by import.

## Feature: Manual Transaction Entry

```gherkin
Feature: Manual Transaction Entry
  As a user
  I want to add transactions manually
  So that I can record cash purchases and other off-bank activity

  KAL-TXN-001 @automated
  Scenario: Add an expense transaction
    Given there is an account "PKO Main"
    And there is an expense category "Food"
    And I am on the Transactions page
    When I press Alt+N or click "New transaction"
    And I select type "Expense"
    And I fill in "Amount" with "45.50"
    And I fill in "Description" with "Supermarket"
    And I select category "Food"
    And I click "Save"
    Then I see a transaction for "45.50" with description "Supermarket" in the list

  KAL-TXN-002 @automated
  Scenario: Add an income transaction
    Given there is an account "PKO Main"
    And there is an income category "Salary"
    And I am on the Transactions page
    When I press Alt+N or click "New transaction"
    And I select type "Income"
    And I fill in "Amount" with "5000.00"
    And I select category "Salary"
    And I click "Save"
    Then I see a transaction for "+5 000.00" in the list

  KAL-TXN-003 @automated
  Scenario: Add a transfer between two accounts
    Given there is an account "PKO Main"
    And there is an account "mBank Savings"
    And I am on the Transactions page
    When I press Alt+N or click "New transaction"
    And I select type "Transfer"
    And I fill in "Amount" with "1000.00"
    And I select source account "PKO Main"
    And I select destination account "mBank Savings"
    And I click "Save"
    Then I see a transfer of "-1 000.00" on "PKO Main" in the list

  KAL-TXN-004 @automated
  Scenario: Transaction requires an amount
    Given there is an account "PKO Main"
    And I am on the Transactions page
    When I press Alt+N or click "New transaction"
    And I leave "Amount" empty
    And I click "Save"
    Then I see a validation error
    And no transaction is created

  KAL-TXN-005 @automated
  Scenario: Filter transactions by account
    Given there are transactions on accounts "PKO Main" and "mBank Savings"
    And I am on the Transactions page
    When I filter by account "PKO Main"
    Then I only see transactions for "PKO Main"

  KAL-TXN-006 @automated
  Scenario: Transaction type column uses translated labels
    Given the UI language is set to Polish
    And there are expense, income, and transfer transactions
    And I am on the Transactions page
    Then the Type column shows "Wydatek", "Przychód", and "Przelew"
    And amount colours still follow the raw type (expense red, income green, transfer neutral)

  KAL-TXN-007 @automated
  Scenario: Add a transaction with a long-form note
    Given there is an account "PKO Main"
    And I am on the Transactions page
    When I press Alt+N or click "New transaction"
    And I fill in "Amount" with "120.00"
    And I fill in "Notes (optional)" with "Bought for mum's birthday"
    And I click "Save"
    Then I see a note icon on the new transaction row
    And hovering the icon shows "Bought for mum's birthday"

  KAL-TXN-008 @automated
  Scenario: Clearing the note removes the indicator
    Given there is a transaction with a note "Receipt #123"
    And I am on the Transactions page
    When I edit the transaction and clear "Notes (optional)"
    And I click "Save"
    Then the row shows no note icon

  KAL-TXN-009 @automated
  Scenario: Picking a known payee fills the category it was last booked to
    Given there is a payee "Biedronka" whose last expense was category "Żywność"
    And I am on the Transactions page
    When I press Alt+N
    And I type "biedr" in "Payee" and pick "Biedronka"
    Then the category is filled with "Żywność"
    And I am told which fields were filled from the last "Biedronka" entry
    And I can still change them before saving

  KAL-TXN-010 @automated
  Scenario: A category I chose myself is never overwritten
    Given there is a payee "Biedronka" whose last expense was category "Żywność"
    And I am on the Transactions page
    When I press Alt+N
    And I select category "Chemia"
    And I pick payee "Biedronka"
    Then the category stays "Chemia"

  KAL-TXN-011 @automated
  Scenario: Typing a payee that does not exist creates it on save
    Given there is no payee "Pasibus"
    And I am on the Transactions page
    When I press Alt+N
    And I type "Pasibus" in "Payee"
    And I fill in the rest of the entry and click "Save"
    Then the transaction is linked to a payee named "Pasibus"
    And "Pasibus" appears on the Payees page

  KAL-TXN-012 @automated
  Scenario: Editing shows the payee but fills nothing
    Given there is an older transaction for payee "Biedronka" in category "Chemia"
    And "Biedronka" has since been booked to "Żywność"
    And I am on the Transactions page
    When I edit the older transaction
    Then the payee field shows "Biedronka"
    And the category is still "Chemia" — editing fills nothing in for me

  KAL-TXN-013 @automated
  Scenario: A transfer has no counterparty to name
    Given there is an internal transfer between two of my own accounts
    And I am on the Transactions page
    When I edit that transfer
    Then there is no payee field, just as there is no category field
    And saving leaves whatever the importer attached to the leg alone

  KAL-TXN-014 @automated
  Scenario: The selection bar totals what I picked
    Given a ledger holding an expense of 128.74 and an income of 9240.00
    And I am on the Transactions page
    When I select both rows
    Then the bar says 2 are selected
    And the selected total reads +9 111.26
    And dismissing the bar unticks the rows it counted
    And clearing the filters leaves no selection bar behind

  KAL-TXN-015 @automated
  Scenario: A transfer between my own accounts nets to nothing
    Given both legs of an internal transfer are on the page
    When I select them
    Then the selected total reads 0.00, with no sign
    And the figure is neither money-in nor money-out
    And a leg on its own counts for nothing either — a transfer records no
      direction, so the net cannot claim one

  KAL-TXN-016 @automated
  Scenario: A filter chip says what it filters
    Given I have narrowed the ledger to my own rows with a search
    When I pick an account from its chip
    Then the chip reads that account's name in place of the field name
    And the link beside the chips offers to clear 2 filters
    And clearing the chip from its own "x" brings the searched rows back
    And a chip opens from the keyboard, without a mouse

  KAL-TXN-017 @automated
  Scenario: A zero amount has no direction
    Given a transaction of 0.00
    When I look at it in the ledger
    Then the amount reads 0.00, with no sign
    And it is painted neither as money in nor as money out

  KAL-TXN-018 @automated
  Scenario: A row's own actions are in reach without scrolling sideways
    Given a ledger of transactions, some of them carrying several tags
    When I look at the ledger on a desktop window
    Then every row shows its edit and split actions
    And the table ends inside the window,
      so no column is reached by scrolling it sideways

  KAL-TXN-019 @automated
  Scenario: A truncated cell reveals its full value on hover
    Given a transaction whose account name is wider than its column
    When I hover the account cell in the ledger
    Then a tooltip shows the account name in full

  KAL-TXN-020 @automated
  Scenario: Typing in the ledger search leaves a single table
    Each keystroke used to fire its own async table refresh; because the render
    awaits the database, two could overlap and paint a second table under the
    first, with the eyebrow count no longer matching the rows below it.

    Given transactions whose description matches a search token
    When I type the token into the ledger search box
    Then the ledger shows exactly one table
    And the eyebrow count matches the table's own "Showing … of N" footer

  KAL-TXN-021 @automated
  Scenario: Editing a transaction keeps the reader on the same page
    Saving a change used to re-read the ledger and snap it back to page 1 at
    the top, so on a long ledger you lost your spot every time you fixed a
    row. Editing one existing row leaves its page (and scroll offset) alone.

    Given a ledger paged across more than one page
    And I have navigated to the second page
    When I edit a transaction shown on that page and save it
    Then the ledger stays on the second page

  KAL-TXN-022 @automated
  Scenario: Reassign the category of several selected transactions at once
    The ledger's multi-select could pair and delete but not recategorise. A
    category is typed, so the action applies to a selection of one income or
    expense type; mixed selections and splits leave it disabled.

    Given several selected transactions that share one expense category
    When I pick a different expense category through "Change category"
    Then every selected transaction shows the new category

  KAL-TXN-023 @automated
  Scenario: A transaction's tags are listed by name
    Given the tags "online", "Subscription" and "Card", created in that order
    And a transaction that carries all three
    When I look at it in the ledger
    Then its tags read "Card", "online", "Subscription"

  KAL-TXN-024 @automated
  Scenario: An amount is more than zero
    Given an account "mKonto" and an expense category "Spożywcze"
    When an API client sends a new expense of 0.00, or of -12.50
    Then the answer is 422 with message_key "errors.transaction.amount_positive" at the field "amount"
    And a bulk request with a row of 0.00 stores none of its rows
    And changing a stored expense of 45.99 to 0.00 is refused the same way
    But an expense of 0.00 stored by an import can still get a new description,
      and the amount it is sent back with is not checked while it stays 0.00

  KAL-TXN-025 @automated
  Scenario: A category goes on rows of its own type
    Given an expense category "Spożywcze" and an income category "Wynagrodzenie"
    When an API client sends an expense in "Wynagrodzenie"
    Then the answer is 422 with message_key "errors.transaction.category_type_mismatch"
      at the field "category_id"
    And a split expense with a line in "Wynagrodzenie" is refused at the field "splits"
    And turning an expense in "Spożywcze" into an income without a new category is refused
    And a new transfer that names a category is refused
    But an old expense stored in "Wynagrodzenie" still saves a new description

  KAL-TXN-026 @automated
  Scenario: A plain expense keeps its category
    Given an expense of 45.99 in "Spożywcze"
    When an API client saves it with category_id null
    Then the answer is 422 with message_key "errors.transaction.type_requires_category"
      at the field "category_id"
    And the expense is still in "Spożywcze"

  KAL-TXN-027 @automated
  Scenario: Editing a transfer keeps its payee and gives it no category
    Given a transfer of 200.00 from "mKonto" to "Oszczędności", whose outgoing side has the payee "Jan Kowalski"
    When an API client saves that side with a new description, payee_id null and category_id null
    Then the side still has the payee "Jan Kowalski" and no category
    And saving it with the category "Spożywcze" is refused with message_key
      "errors.transaction.transfer_no_category"

  KAL-TXN-028 @automated
  Scenario: Deleting a selection is all or none
    Given three expenses, one of them split and one with a tag
    When an API client posts their ids to /api/v1/transactions/bulk/delete
    Then the answer says 3 rows went, and none of them, their split lines or their tags are left
    And a request that names an id that is gone is 404 with message_key
      "errors.transaction.rows_gone", and deletes nothing
    And a request with no ids, more than 1000 ids or an id over 2147483647 is 422
    And ids of another family are not there: 404
    And a loan or a holding purchase that named a deleted row stays, without the link

  KAL-TXN-029 @automated
  Scenario: Deleting one side of a transfer deletes the transfer
    Given a transfer of 200.00 from "mKonto" to "Oszczędności"
    When I delete its outgoing side, alone or in a selection
    Then both sides are gone, and the bulk answer says 2 rows went
    And the balance of neither account still counts the transfer

  KAL-TXN-030 @automated
  Scenario: A stale save says who changed the row and when
    Given an expense loaded by an API client
    When it is saved from somewhere else first
    And the client saves its copy with the expected_updated_at it loaded
    Then the answer is 409 with code "stale_write", an English message,
      message_key "errors.transaction.stale_write_elsewhere"
      and the time of the newer change in params as changed_at
    And when another member made the change, params name them as changed_by

  KAL-TXN-031 @automated
  Scenario: The server works out a transfer between two currencies
    Given a transfer of 100.00 PLN to an EUR account
    When an API client asks /api/v1/transactions/transfers/quote with exchange_rate 0.2315
    Then the answer is a destination amount of 23.15
    And asked with a destination amount of 23.00, the rate is 0.230000
    And asked for 3.00 with a destination amount of 10.00, the rate is 3.333333

  KAL-TXN-032 @automated
  Scenario: A payee's last booking of the same type
    Given the payee "Jan Kowalski" booked as an expense in "Spożywcze" on 2026-11-02
    And as an income in "Wynagrodzenie" on 2026-11-10
    When an API client asks for the payee's last booking of type expense
    Then the answer is the category "Spożywcze"
    And without a type it is still "Wynagrodzenie", the latest of any type

  KAL-TXN-033 @automated
  Scenario: A changed category comes back with a rule suggestion
    Given three expenses of the payee "Żabka" in "Spożywcze"
    And a fourth one in "Transport"
    When an API client moves the fourth one to "Spożywcze"
    Then the answer carries a rule suggestion for "Żabka" in "Spożywcze", from 4 rows
    And a save that does not change the category carries none

  KAL-TXN-034 @automated
  Scenario: Nets of PLN and EUR rows are kept apart
    Given an expense of 128.74 on a PLN account
    And expenses of 20.00 and 4.50 on a EUR account, in the same week
    When an API client asks for the page grouped by week
    Then the week's band has two nets: EUR -24.50 and PLN -128.74, never one sum
    And the net of a selection of the three rows is the same two nets
    And a selection of transfers alone has no net at all

  KAL-TXN-035 @automated
  Scenario: Export the ledger from the Transactions page
    Given there are recorded transactions
    When I open the Transactions page
    And I click "Export"
    Then a CSV file of the whole ledger is downloaded
    And it is the same file Settings → Data offers (KAL-SET-020)
```

## Feature: Quick Entry

Consistency is the hard part of tracking finances. Whether entries are
made daily, weekly, or monthly, entering a batch of transactions by hand
must be possible without touching the mouse.

```gherkin
Feature: Quick Entry
  As a user
  I want a keyboard-first, low-friction entry flow
  So that entering transactions regularly does not wear me down

  KAL-QIK-001 @automated
  Scenario: Add an expense using the keyboard only
    Given I am on the Transactions page
    When I press the "new transaction" shortcut
    And I fill the form navigating fields with Tab
    And I press Enter to save
    Then the transaction is saved without any mouse interaction

  KAL-QIK-002 @automated
  Scenario: Quick entry remembers the previous context
    Given I have just saved a transaction for account "mBank" dated 2026-07-05
    When the entry form reopens
    Then "mBank" and 2026-07-05 are preselected

  KAL-QIK-003 @automated
  Scenario: Batch entry keeps the form open
    Given I am entering my weekly backlog of receipts
    When I save a transaction with "save and add next"
    Then the form clears amount and payee but stays open
    And the account and date persist for the next entry

  KAL-QIK-004 @automated
  Scenario: Through the API, a new transaction starts where the last one was saved
    Given accounts "Alior" and "mBank", and "mBank" is the default account in Settings
    When a page asks where a new transaction starts
    Then the answer is "mBank" and today
    When a transaction on "Alior" dated 2026-07-05 is saved and the page says so
    Then a new transaction starts on "Alior" and 2026-07-05
    And on a later day it starts on "Alior" and that day

  KAL-QIK-005 @automated
  Scenario: Through the API, a remembered account that is gone falls back
    Given the last save was on an account deleted since, and no default account is set
    When a page asks where a new transaction starts
    Then the answer is the first account by name
    And a family with no account gets no account and today
    And remembering an account of another family is refused, nothing kept
```

## Feature: Transaction Splits

A single receipt ("Lidl 214,50 zł") often spans categories the user
tracks separately (groceries vs alcohol). Splitting must be fast.

```gherkin
Feature: Transaction Splits
  As a user
  I want to split a transaction across categories
  So that I can track things like alcohol separately from groceries

  KAL-SPL-001 @automated
  Scenario: Split an expense into two categories
    Given an expense of 214.50 at payee "Lidl" categorised "Groceries"
    When I split it into 180.00 "Groceries" and 34.50 "Alcohol"
    And I save the split
    Then the transaction shows two split lines
    And the transaction total is still 214.50

  KAL-SPL-002 @automated
  Scenario: Split lines must sum to the original amount
    Given I am splitting an expense of 214.50
    When the split lines sum to 200.00
    Then I see the remaining 14.50 highlighted
    And I cannot save until the lines sum to 214.50

  KAL-SPL-003 @automated
  Scenario: Split lines feed category reports
    Given a saved split of 180.00 "Groceries" and 34.50 "Alcohol"
    When I open spending by category for the month
    Then "Alcohol" includes 34.50 from the split
    And "Groceries" includes 180.00 from the split

  KAL-SPL-004 @automated
  Scenario: Edit an existing split
    Given a transaction with a saved split
    When I change a split line amount and rebalance
    And I save
    Then the updated split lines are stored

  KAL-SPL-005 @automated
  Scenario: Split row shows indicator and category summary
    Given a saved split of 180.00 "Groceries" and 34.50 "Alcohol"
    When I open the transactions table
    Then the split row shows a split icon next to the category
    And the category cell reads "Split (2)"
    And a non-split row shows neither the icon nor that label

  KAL-SPL-006 @automated
  Scenario: Split row action opens the editor pre-armed
    Given a plain expense in the transactions table
    When I click the row's "Split" action
    Then the edit dialog opens with the split switch ON
    And the split editor is visible with empty lines ready
    When I add two balanced lines and save
    Then the table shows the split indicator on that row
```

## Feature: Pagination and Grouping

```gherkin
Feature: Transaction Pagination and Grouping
  As a user
  I want to control how many transactions I see and group them by time
  So that I can navigate large datasets efficiently

  KAL-PAG-001 @automated
  Scenario: Change page size
    Given there are 60 transactions in the database
    And I am on the Transactions page with page size 100
    When I select "50" in the page size selector
    Then I see exactly 50 transaction rows
    And the pagination shows "Page 1 of 2"

  KAL-PAG-002 @automated
  Scenario: Group transactions by month
    Given there are transactions from different months
    And I am on the Transactions page
    When I select "Month" in the grouping toggle
    Then I see month separator rows between groups of transactions

  KAL-PAG-003 @automated
  Scenario: Group transactions by week
    Given there are transactions from different weeks
    And I am on the Transactions page
    When I select "Week" in the grouping toggle
    Then I see week separator rows (e.g. "Week 12 · 16 – 22 March") between groups

  KAL-PAG-004 @automated
  Scenario: Navigate to next page
    Given there are 60 transactions
    And I am on the Transactions page with page size 50
    When I click the next page button
    Then I see the next 10 transactions
    And the pagination shows "Page 2 of 2"

  KAL-PAG-005 @automated
  Scenario: A group separator carries that group's net
    Given one week holds an income of 9240.00 and an expense of 128.74
    And I am on the Transactions page
    When I group the ledger by week
    Then that week's separator shows +9 111.26 beside its label
    And the figure is the net of the rows on this page
    And transfers are left out of it, the same way the selection total
      leaves them out

  KAL-PAG-006 @automated
  Scenario: An API client gets one page of the ledger, cut by the server
    Given 60 transactions
    When an API client asks GET /api/v1/ledger for page 1 with a page size of 25
    Then it gets 25 rows, newest first, with the total 60 and 3 pages
    And an expense of 50.00 reads -50.00 and counts in the net
    When it asks for page 9
    Then it is served page 3 with 10 rows, and the answer says page 3
    And a page size below 25 or above 500 is refused
    And a page with more rows, tags and payees takes no more queries
    And another family's rows are not there, and nobody signed out gets any

  KAL-PAG-007 @automated
  Scenario: A ledger row says what the ledger shows about it
    Given an expense of 84.20 in "Jedzenie → Zakupy" at payee "Lidl" with a note
    And the tags "online", "Subscription" and "Card"
    And a split expense of 60.00 "Jedzenie → Zakupy" and 40.00 "Jedzenie → Kawiarnia"
    When an API client reads the ledger page
    Then the first row's category reads "Jedzenie → Zakupy", its payee "Lidl",
      its tags "Card", "online", "Subscription", and it says who added it
    And the split row has no category of its own, and its lines name theirs
    And GET /api/v1/transactions/{id} carries the same tags and who added the row
    And the ledger and GET /api/v1/transactions/ filter by tag and by "Added by"

  KAL-PAG-008 @automated
  Scenario: The ledger page cuts its rows into bands with their nets
    Given the week from 29 June to 5 July 2026 holds an income of 9240.00,
      an expense of 128.74 and a transfer of 1000.00 between two accounts
    When an API client asks for the page grouped by week
    Then one band from 2026-06-29 to 2026-07-05, week 27, covers 4 rows
      with the net 9111.26
    And the transfer's two rows do not count in the net
    When it asks for the page grouped by month
    Then July nets -128.74 and June 9240.00
    When the weeks start on the 1st of the month
    Then the bands are 1 to 7 July and 29 to 30 June

  KAL-PAG-009 @automated
  Scenario: Upcoming planned rows head the first page of the API's ledger
    Given 30 recorded transactions and the plan "Czynsz" of 2500.00 due in 2 days
    When an API client asks for page 1 with 7 days of upcoming rows
    Then the first row is the plan's, with its key, plan id and name, 2 days ahead,
      reading -2500.00, not counted in the net and added by nobody
    And the total still counts 30 rows
    And its band, holding only the promise, has no net
    And page 2, a tag filter and an "Added by" filter show no planned row

  KAL-PAG-010 @automated
  Scenario: The server totals a selection of ledger rows
    Given the week of KAL-PAG-008
    When an API client asks for the net of the income, the expense and one transfer leg
    Then the answer is 3 rows and 9111.26
    And an id that is not a transaction of the family refuses the whole sum
    And an empty list, more than 1000 ids or an id out of range is refused

  KAL-PAG-011 @automated
  Scenario: The ledger's search says when it stopped reading
    Given 5 transactions described "Zakupy 1" to "Zakupy 5"
    And the search reads at most 3 rows
    When an API client searches the ledger for "ZAKUPY"
    Then it gets the 3 newest, and the answer says the search was cut short
    And without the limit it gets all 5 and the answer says it was not
    And a search longer than 200 characters is refused

  KAL-PAG-012 @automated
  Scenario: The API names who can have added a row
    Given a family of one member
    Then GET /api/v1/ledger/members lists that member and says it is no household
    When "Ewa" and a member without a display name join
    Then the list names "Ewa" and the start of the other's e-mail address, without the address
    And it says the family is a household
```

## Feature: mBank CSV Import

```gherkin
Feature: mBank CSV Import
  As a user
  I want to import transactions from an mBank CSV export
  So that I do not have to enter them manually

  KAL-CSV-001 @automated
  Scenario: Successful import of an mBank file
    Given there is an account "mBank PLN"
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I select profile "mBank"
    And I select account "mBank PLN"
    And I select default expense category "Other Expenses"
    And I select default income category "Other Income"
    And I upload a valid mBank CSV file
    Then I see a preview with parsed transactions
    When I click "Import"
    Then I see a success message with the count of imported transactions
    And the transactions appear on the Transactions page

  KAL-CSV-002 @automated
  Scenario: Duplicate transactions are skipped when the option is checked
    Given I have already imported an mBank CSV file
    And I am on the Import page
    And "Skip duplicates" is checked
    When I upload the same mBank CSV file again
    And I click "Import"
    Then I see a message showing 0 new and N skipped transactions

  KAL-CSV-003 @automated
  Scenario: Import blocked when file currency differs from account currency
    Given there is a PLN account "mBank PLN"
    And I am on the Import page
    When I select account "mBank PLN"
    And I upload an mBank CSV file denominated in EUR
    And I click "Import"
    Then I see an error message about currency mismatch
    And no transactions are imported

  KAL-CSV-004 @automated
  Scenario: Transfers to registered accounts are detected automatically
    Given there is an account "mBank PLN" with external number "55114020040000330278886836"
    And there is an account "mBank Savings" with external number "12114020040000330299991234"
    And I import an mBank file for "mBank PLN" that contains a transfer to "12114020040000330299991234"
    Then that transaction is imported as type "Transfer"
    And the other transactions are imported as "Expense" or "Income"

  KAL-CSV-005 @automated
  Scenario: User maps columns of an unrecognised CSV and imports it
    Given there is an account "Revolut PLN"
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    And the profile is "Generic CSV"
    When I upload a CSV whose headers the alias parser does not know
    Then I see the column-mapping step with the first rows of the file
    When I map date, amount and description to the correct columns
    Then the preview updates with parsed transactions
    When I select account and default categories and click Import
    Then the transactions are imported successfully

  KAL-CSV-006 @automated
  Scenario: Mapping step pre-fills from alias detection
    Given I am on the Import page with profile "Generic CSV"
    When I upload a CSV with recognised headers (date, amount, description)
    Then the mapping dropdowns are pre-selected from the alias parser
    And I see a preview with parsed transactions without remapping

  KAL-CSV-007 @automated
  Scenario: Invalid mapping shows inline errors and blocks import
    Given I am on the Import page with an uploaded generic CSV
    When I clear the required date column mapping
    Then I see an inline mapping error
    And the file is not Ready
    And the Import button stays disabled

  KAL-CSV-008 @automated
  Scenario: Coverage panel shows last import and newest transaction date
    Given there is an account "mBank PLN"
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I import a CSV into "mBank PLN"
    Then the account coverage panel shows "mBank PLN" with a last-import
      filename and a newest transaction date
    And an account with no imports shows "—" for last import

  KAL-CSV-009 @automated
  Scenario: Accounts page shows last activity per account
    Given there is an account "mBank PLN" with imported transactions
    And there is an account "Cash" with no transactions
    When I open the Accounts page
    Then "mBank PLN" shows a last-activity date
    And "Cash" shows "—" for last activity

  KAL-CSV-010 @automated
  Scenario: User starts a second import without reloading
    Given I have completed an import on the Import page
    When I click "Start new import"
    Then the queue and summary are cleared
    And I am back at the Upload step
    When I upload another CSV file and import it
    Then the new file is imported successfully
    And I never had to reload the page

  KAL-CSV-011 @automated
  Scenario: Skipped duplicates are listed with the matching rule explained
    Given the ledger already contains a transaction matching a CSV row
      on account, date, amount and description
    And I am on the Import page
    And "Skip duplicates" is checked
    When I hover the help icon next to "Skip duplicates"
    Then I see an explanation that a row is skipped when the same
      account, date, amount and description already exist
    When I upload a CSV that includes that duplicate row and import it
    Then the import summary shows an expandable "Skipped N duplicates" list
    And the list includes the date, amount and description of the skipped row

  KAL-CSV-012 @automated
  Scenario: Import page is readable in dark mode
    Given I am on the Import page in dark mode
    When I upload a CSV file so the preview chips and metadata banner appear
    Then the Expenses, Income and Transfers chips are readable
    And the mBank metadata banner is readable
    And the same elements remain readable after switching to light mode

  KAL-CSV-013 @automated
  Scenario: Multi-file queue keeps per-file account and mapping
    Given there are accounts "mBank PLN" and "PKO PLN"
    And I am on the Import page with profile "Generic CSV"
    When I upload "mbank-2025-10.csv" and "pko-2025-10.csv" in one session
    Then I see two queue rows
    When I select the mBank file and set account "mBank PLN" and its column mapping
    And I select the PKO file and set account "PKO PLN" and its column mapping
    Then each file keeps its own account and mapping when I switch between them

  KAL-CSV-014 @automated
  Scenario: Remember mapping creates an import rule with suggested pattern
    Given I am on the Import page with a mapped generic CSV "mbank-2025-10.csv"
    And "Remember this mapping" is checked
    When I import the file
    Then an import rule is saved with filename pattern "mbank-*.csv"
    And I can edit the suggested pattern before confirming

  KAL-CSV-015 @automated
  Scenario: Saved import rule auto-populates the next upload
    Given a saved import rule pattern "mbank-*.csv" for account "mBank PLN"
      with a column mapping
    And I am on the Import page
    When I upload "mbank-2025-11.csv"
    Then the queue row shows chip "Rule: mbank-*.csv"
    And the account and column mapping are pre-filled from the rule
    And I can still override them before importing

  KAL-CSV-043 @automated
  Scenario: A saved filename rule decides the account before the statement number
    The import resolves the target account in one order, on the page and in the
    import service alike: an account chosen explicitly, else a saved filename
    rule, else the account whose stored number matches the mBank statement.

    Given an account "Savings" registered with number "55 1140 2004 0000 3302 9999 6836"
    And a saved import rule "mkonto_*" for account "mKonto"
    When I upload the mBank statement "mkonto_2026-07.csv" of account "55 1140 2004 0000 3302 9999 6836"
    Then the account is "mKonto", from the rule
    When I upload the same statement as "statement.csv", which no rule matches
    Then the account is "Savings", from its number
    And importing a file whose rows are all duplicates creates no payees for them

  KAL-CSV-016 @automated
  Scenario: More specific filename pattern wins on match
    Given saved rules "mbank-*.csv" and "mbank-2025-*.csv" for different accounts
    When I upload "mbank-2025-11.csv"
    Then the rule "mbank-2025-*.csv" is applied
    And when two rules tie on specificity the one with later last_used_at wins

  KAL-CSV-041 @automated
  Scenario: Remember this mapping never suggests a rule that catches every account
    mBank names a statement "<last 8 account digits>_<from>_<to>.csv". Replacing
    its first digit block kept the dates and dropped the account, so one saved
    rule sent every statement of that period to the first file's account.

    Given an account registered with number "55 1140 2004 0000 3302 4444 0393"
    When I upload the mBank statement "44440393_261011_261109.csv"
    Then the account is chosen by its number
    And "Remember this mapping" starts unticked
    When I tick it
    Then the suggested filename pattern is "44440393_*_*.csv"
    And a pattern made only of wildcards and separators, such as "*_*_*.csv",
      is never suggested and cannot be saved

  KAL-CSV-042 @automated
  Scenario: Leaving the import page with an unfinished queue asks first
    The queue lives only in the page's memory (it is not persisted: with
    Redis/Valkey it would hold plain-text statement rows), so leaving drops it.

    Given I have uploaded two files to the import queue and not imported them
    When I click a sidebar link or go back
    Then the page asks whether to leave the import
    When I reload or close the tab
    Then the browser asks whether to leave the page
    And cancelling either question keeps me on the import page with both files queued
    When every file in the queue has been imported
    Then leaving the page asks nothing

  KAL-CSV-044 @automated
  Scenario: A file already imported into the account is refused until I import it again
    The import page and POST /api/v1/imports share one rule (spa-import-wave-b).

    Given I have imported "test_import.csv" into "Import Again Account"
    When I import the same file into the same account
    Then its summary line says it failed because the file was already imported
    And nothing is written
    When I press "Import again" beside it
    Then the file is imported, with its rows skipped as duplicates

  KAL-CSV-045 @automated
  Scenario: A file longer than one import takes is warned about and refused
    The cap is the server's `max_rows` (GET /api/v1/imports/profiles); the page
    reads it, so the scenario names no number (spa-import-wave-b).

    Given a CSV file with one row more than the import takes
    When I upload it and choose its account and categories
    Then Preview says how many rows the file has and how many one import takes
    When I press Import
    Then its summary line says it failed, with the same words
    And nothing is written

  KAL-CSV-046 @automated
  Scenario: An mBank statement number that matches two accounts is said, not guessed
    The account found from the statement number (KAL-CSV-043) needs exactly one
    match; with two, the page picks neither (spa-import-wave-b).

    Given two of my accounts whose stored numbers both match an mBank statement's number
    When I upload that statement
    Then the page warns "More than one account matches that account number."
    And the file is queued with its rows loaded and no account chosen from the number
    And a default account for this batch, when one is chosen, stays the file's account

  KAL-CSV-047 @automated
  Scenario: A batch account never moves a file off the account its number found
    The batch account fills only files nothing else chose an account for; a file
    whose mBank statement number found its account keeps it (spa-import-wave-b).

    Given an account "Savings" registered with the number of an mBank statement
    And "Cash" chosen as the default account for this batch
    When I upload that statement
    Then its account is "Savings", from its number
    When I choose "Other" as the default account for this batch
    Then the statement's account is still "Savings"

  KAL-CSV-017 @automated
  Scenario: Disabled import rule stops matching; delete removes it
    Given a saved import rule "mbank-*.csv" that matches my uploads
    When I disable the rule in Settings → Import
    And I upload "mbank-2025-12.csv"
    Then the rule is not applied
    And the rule still appears in the saved rules list
    When I delete the rule
    Then it is removed permanently from the list

  KAL-CSV-018 @automated
  Scenario: Bulk default account applies only when no rule matches
    Given a saved import rule "mbank-*.csv" for account "mBank PLN"
    And I am on the Import page
    When I set the bulk default account to "Cash"
    And I upload three unmatched CSVs and one "mbank-2025-10.csv"
    Then the three unmatched files use account "Cash"
    And the mBank file keeps the rule's account "mBank PLN"

  KAL-CSV-019 @automated
  Scenario: Wise CSV auto-detects and uses merchant as description
    Given there is an account "Wise JPY"
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I upload a valid Wise CSV file
    Then the profile is auto-detected as "Wise"
    And I see metadata with currency "JPY"
    And the preview shows merchant "Japanpost Bank(245950) GIFU" for a card purchase
    When I select account "Wise JPY"
    And I select default expense category "Other Expenses"
    And I select default income category "Other Income"
    And I click "Import"
    Then the transactions are imported successfully

  KAL-CSV-020 @automated
  Scenario: Dropping a file after a completed run starts a fresh queue
    Given I have completed an import on the Import page
    And the summary with "Start new import" is showing
    When I upload another CSV file without clicking "Start new import"
    Then the queue holds only the new file
    And the import button reads "Import 1 file"
    When I click "Import"
    Then only the new file's rows are added to the ledger
    And the previously imported file's transactions are not duplicated
    When I later drop two files at once onto the finished queue
    Then both new files are queued and the finished one is gone

  KAL-CSV-021 @automated
  Scenario: Clearing a failed file is called out, not silent
    Given a file in the queue failed to import
    When I upload another CSV file
    Then the failed file is cleared from the queue with the rest of the run
    And I am told the failed file was not imported
    And the queue holds only the new file

  KAL-CSV-022 @automated
  Scenario: Wise QIF statement imports through the same Wise profile
    Given there is an account "Wise JPY"
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I upload a valid Wise QIF file under its Wise download name
    Then the profile is auto-detected as "Wise"
    And the metadata banner shows the statement period
    And the banner shows currency "JPY", read from the download name
    And the period is the one the transactions cover, not the one the name requests
    And the preview shows payee "Japanpost Bank(245950) GIFU" for a card purchase
    And the card holder name in the QIF memos is nowhere on the page
    When I select account "Wise JPY"
    And I select default expense category "Other Expenses"
    And I select default income category "Other Income"
    And I click "Import"
    Then the transactions are imported successfully

  KAL-CSV-023 @automated
  Scenario: A QIF whose currency only its name knows is guarded by that name
    A Wise QIF names no currency in its body, so nothing used to stop a JPY
    statement landing on a PLN account and being read as PLN. The download
    name carries the currency, and the guard now reads it there.

    Given there is an account "Wise PLN" in PLN
    And I am on the Import page
    When I upload a Wise QIF file whose download name says "JPY"
    And I select account "Wise PLN"
    And I click "Import"
    Then the import is blocked
    And I am told the file currency does not match the account currency

  KAL-CSV-024 @automated
  Scenario: A renamed statement stays unknown, and unknown never blocks
    Reading the name is best-effort. A user who renamed their download must
    still be able to import it — refusing would leave the file no way in at
    all, which is worse than the gap this guard closes.

    Given there is an account "Wise PLN" in PLN
    And I am on the Import page
    When I upload that same Wise QIF renamed to "foo.qif"
    Then the metadata banner shows no currency
    When I select account "Wise PLN"
    And I click "Import"
    Then the transactions are imported successfully

  KAL-CSV-025 @automated
  Scenario: Auto-detected columns are marked as such
    Given I am on the Import page
    When I upload a CSV whose headers name their columns
    Then the fields the importer filled in carry an "auto" mark
    And changing one of them by hand takes its mark away

  KAL-CSV-026 @automated
  Scenario: Parse failures are named on the mapping step
    Given I am on the Import page
    When I upload a CSV where some rows cannot be read
    Then a strip under the sample rows says how many, and which rows
    And it points at the column mapping as the thing to look at

  KAL-CSV-027 @automated
  Scenario: The progress line says which step I am on
    Given I am on the Import page
    Then the step I am on is filled and the ones behind it are ticked
    And the file's sample sits beside the pickers that map it

  KAL-CSV-028 @automated
  Scenario: The import page shows one step at a time
    Given I am on the Import page
    When I upload a CSV whose columns are not recognised
    Then only the column mapping is on screen, under the file's name
    And "Back" returns me to the step before it without losing my work
    And a step the file has already passed is clickable on the progress line
    And a step this file does not have is ticked but is not a link
    And the steps I can walk to answer the keyboard as well as the mouse

  KAL-CSV-029 @automated
  Scenario: Continue refuses a step that is not finished, and says why
    Given I am on the Import page with no file uploaded
    Then "Continue" is disabled and says "Upload a file to continue."
    When I upload a CSV and reach the settings step
    Then "Continue" stays disabled until I choose where the rows go
    And the last thing it asks for is "Select a default income category."

  KAL-CSV-030 @automated
  Scenario: Wise MT940 statement imports through the same Wise profile
    MT940 is the format accounting tools already batch-import, so the same
    statement must go in without being converted to CSV first. It says less
    than the CSV: there are no merchant names in it at all, only the Wise
    transaction id, and that is what the ledger gets.

    Given there is an account "Wise JPY" in JPY
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I upload a valid Wise MT940 file
    Then the profile is auto-detected as "Wise"
    And the banner shows the account the statement is for
    And the metadata banner shows the statement period
    When I select account "Wise JPY"
    And I select default expense category "Other Expenses"
    And I select default income category "Other Income"
    Then the preview shows the Wise transaction id as the description
    When I click "Import"
    Then the transactions are imported successfully

  KAL-CSV-031 @automated
  Scenario: An MT940 states its own currency, so renaming it changes nothing
    A Wise QIF hides its currency in the download name, which is why a renamed
    QIF imports with no currency at all. MT940 carries the currency in its
    balance fields, so the guard reads it off the file itself and a renamed
    upload is guarded exactly as the original was.

    Given there is an account "Wise PLN" in PLN
    And I am on the Import page
    When I upload that same Wise MT940 under a name that says nothing
    Then the banner shows currency "JPY", read from the file itself
    When I select account "Wise PLN"
    Then the import is blocked
    And I am told the file currency does not match the account currency

  KAL-CSV-032 @automated
  Scenario: Wise XLSX statement imports through the same Wise profile
    The fourth shape Wise offers for one statement, and the only binary one.
    A workbook decoded as text is noise, so the upload is recognised by its
    bytes rather than by anything the importer can read as characters.

    Given there is an account "Wise JPY" in JPY
    And there is an expense category "Other Expenses"
    And there is an income category "Other Income"
    And I am on the Import page
    When I upload a valid Wise XLSX file
    Then the profile is auto-detected as "Wise"
    And the banner shows currency "JPY", read from the sheet
    And the metadata banner shows the statement period
    When I select account "Wise JPY"
    And I select default expense category "Other Expenses"
    And I select default income category "Other Income"
    Then the preview shows the merchant, not the English card wording
    When I click "Import"
    Then the transactions are imported successfully

  KAL-CSV-033 @automated
  Scenario: Import history is visible without hunting through nested panels
    Given I am on the Import page's Format step
    When I open the "Account coverage and recent imports" reference panel
    Then the file-history list is already expanded, not collapsed behind a
      second click

  KAL-CSV-034 @automated
  Scenario: Import page opens on the format step and the chosen format highlights
    The first question is which bank, and its answer shapes every step after
    it — so the page opens on Format, not a step past it. The format can be
    chosen before any file exists and lights up at once, instead of being a
    dead click until something is uploaded.

    Given I am on the Import page
    Then the format step is on screen, not the upload step
    When I choose the "mBank" format before uploading anything
    Then the mBank format is visibly selected

  KAL-CSV-035 @automated
  Scenario: The import settings step links to the saved import rules
    Saved column mappings live in Settings → Import; the import flow never
    pointed there. The settings step, beside "Remember this mapping", carries a
    link to that list, opening in a new tab so the in-progress import survives.

    Given I have a parsed file on the import settings step
    Then there is a "Manage saved mappings" link to Settings → Import

  KAL-CSV-036 @automated
  Scenario: Re-clicking the step you are on does not wedge the next step
    The progress line lets you click the step already on screen; doing so
    changes nothing but the record that you chose it. It must not drop the
    next click — a repaint for a step that did not move used to swallow it.

    Given I am on the Import page's Format step
    When I click the Format step again
    And then click the Upload step
    Then the upload step is on screen

  KAL-CSV-037 @automated
  Scenario: Transfer suggestions scroll within a capped list, accept-all stays put
    A long run of transfer suggestions used to grow the Confirm step's card
    until the accept-all control below it was pushed off-screen. The pair list
    now scrolls inside a bounded box, and accept-all sits in a footer under it.

    Given an import run produced transfer-pair suggestions
    Then the suggestion list is capped and scrolls within its own box
    And the accept-all control stays in the card footer, not below the list

  KAL-CSV-038 @automated
  Scenario: An unknown file currency shows no mismatch warning
    When a file carries no currency, the import settings must not warn that the
    empty file currency differs from the account currency. This mirrors the
    import-readiness guard, which already skips the mismatch block on a falsy
    currency. A warning is shown only when both currencies are known and differ.

    Given a file whose currency is unknown
    And a target account denominated in "PLN"
    Then no currency-mismatch warning is shown
    But a file denominated in "EUR" against that account does warn

  KAL-CSV-039 @automated
  Scenario: An mBank transfer to an own account is detected against its stored number
    Kaleta stores an own account's number as the import saved it - before
    0.9, only its last 10 digits - while the statement names the counterparty
    by its full 26-digit number. A row is a transfer when the statement
    number ends with a stored one; a number learned from one file counts for
    the next file of the same session; the account being imported into is
    never its own transfer.

    Given an own account whose stored number is "0222220392"
    And an mBank statement for another account with a "PRZELEW WŁASNY" of 300.00
      to "12 1140 2004 0000 3302 2222 0392"
    When I import it
    Then the preview shows "Transfers: 1"
    And the row is stored as a transfer with is_internal_transfer true
    When I then import, on the same page, a statement for the savings account
      with a transfer back to the first account's number
    Then that row is stored as a transfer too

  KAL-CSV-040 @automated
  Scenario: The mBank preview shows the description the row will be stored with
    mBank's "Opis operacji" names only the operation type. The preview, the
    duplicate check and the commit read one description, built when the file
    is parsed.

    Given an mBank statement with a card purchase whose "Opis operacji" is
      "ZAKUP PRZY UŻYCIU KARTY" and whose "Tytuł" is
      "LIDL KASPROWICZA 01/INOWROCLAW  DATA TRANSAKCJI: 2026-10-10"
    When the file is parsed for import
    Then the preview's description reads "LIDL KASPROWICZA 01/INOWROCLAW"
    And a transfer row is still stored as "Nadawca/Odbiorca — Tytuł"
```

## Feature: Transfer Recognition

Bank CSV exports are bookkeeping-style: a transfer between own accounts
shows up as an expense on one side and income on the other, corrupting
totals. Transfers must be recognisable — automatically where possible,
manually otherwise.

```gherkin
Feature: Transfer Recognition
  As a user
  I want transfers between my own accounts recognised as transfers
  So that they do not inflate my income and expense totals

  KAL-TRF-001 @automated
  Scenario: Manually pair two imported rows as a transfer
    Given an imported expense of 500.00 on "mBank" dated 2026-07-01
    And an imported income of 500.00 on "PKO BP" dated 2026-07-01
    When I select both and choose "Mark as transfer"
    Then the two rows become one transfer between "mBank" and "PKO BP"

  KAL-TRF-002 @automated
  Scenario: Import suggests transfer pairs across accounts
    Given imports on two accounts contain matching amounts within 2 days
    When I review the import
    Then the matching rows are suggested as transfer pairs
    And I can accept or dismiss each suggestion

  KAL-TRF-003 @automated
  Scenario: Recognised transfers are excluded from totals
    Given a recognised transfer of 500.00 between my accounts
    When I open the dashboard's month widgets
    Then this month's income and expense totals exclude the 500.00
    And the transfer is listed in the ledger with neutral colouring

  KAL-TRF-004 @automated
  Scenario: Double-clicking "accept transfer" does not raise an error
    Given a suggested transfer pair on the import Confirm step
    When I double-click "Accept" on that pair before it finishes
    Then the pair is linked exactly once
    And no error notification is shown for the second click

  KAL-TRF-005 @automated
  Scenario: Each transfer leg is signed by its direction in the ledger
    Given a recognised transfer of 500.00 from "mBank" to "PKO BP"
    When I view each leg in the ledger
    Then the leg on "mBank" reads -500.00, money leaving the account
    And the leg on "PKO BP" reads +500.00, money arriving on the account
```

## Feature: Auto-categorisation Rules

Recurring merchants should not need recurring clicks: a purchase in
Lidl is groceries by default.

```gherkin
Feature: Auto-categorisation Rules
  As a user
  I want rules and suggestions that categorise transactions for me
  So that repeated merchants stop costing me manual work

  KAL-RUL-001 @automated
  Scenario: Create a categorisation rule
    Given I am on the Rules page
    When I add a rule: description contains "LIDL" sets category "Groceries"
    Then the rule appears in the rules list

  KAL-RUL-002 @automated
  Scenario: Rules apply during CSV import
    Given a rule mapping "LIDL" to "Groceries"
    When I import a CSV containing a LIDL transaction
    Then the imported transaction is pre-categorised "Groceries"

  KAL-RUL-003 @automated
  Scenario: Suggest a rule from repeated manual categorisation
    Given I have manually set "Groceries" on three "LIDL" transactions
    When I categorise a fourth "LIDL" transaction the same way
    Then Kaleta offers to create the matching rule

  KAL-RUL-004 @automated
  Scenario: Manual category always wins over a rule
    Given a rule mapping "LIDL" to "Groceries"
    And an imported LIDL transaction pre-categorised "Groceries"
    When I change its category to "Alcohol"
    Then the manual category is kept and the rule does not reapply

  KAL-RUL-005 @automated
  Scenario: The rule category picker shows the category tree
    Given a root category "Transport" with a child "Fuel"
    When I open the category picker in the Add-rule dialog
    Then the child shows as "Transport → Fuel" and the root shows on its own

  KAL-RUL-006 @automated
  Scenario: Edit a categorisation rule
    Given a rule mapping "LIDL" to "Groceries" with priority 10
    When I change its pattern, its category and its priority, and switch it off
    Then the rules list shows the new values

  KAL-RUL-007 @automated
  Scenario: Delete a categorisation rule
    Given a rule mapping "LIDL" to "Groceries"
    When I delete the rule and confirm
    Then the rule is gone from the list
    And cancelling the question deletes nothing

  KAL-RUL-008 @automated
  Scenario: A rule needs a pattern and a category
    Given I am on the Rules page
    When I save a rule with a blank pattern, or without a category
    Then I see what is missing and the form stays open

  KAL-RUL-009 @automated
  Scenario: The rule with the highest priority comes first
    Given the rules "ŻABKA" with priority 20 and "LIDL" with priority 10
    When I give "LIDL" the priority 30
    Then "LIDL" stands above "ŻABKA" in the rules list

  KAL-RUL-010 @automated
  Scenario: An API client reads the lines of a category picker
    Given the root categories "Żywność" and "Łazienka", and "Transport" with the children "Ubezpieczenie" and "Ćwiczenia"
    When an API client sends GET /api/v1/categories/options
    Then the lines come by the Polish alphabet, each root before its own children
    And a child comes as "Transport → Ćwiczenia"

  KAL-RUL-011 @automated
  Scenario: Find a category by typing a part of its name
    Given a root category "Transport" with a child "Fuel"
    When I type "fuel" in the category picker of a rule
    Then only "Transport → Fuel" is offered, and the keyboard can pick it

  KAL-RUL-012 @automated
  Scenario: Change a rule that somebody else has deleted
    Given the Rules page shows a rule that was deleted meanwhile
    When I save a change to it
    Then the form closes and the rule is gone from the list
```

---

# Workflow 3 — Monthly cycle

Close last month, plan the next one against history, and keep recurring commitments visible.

## Feature: Monthly Readiness

```gherkin
Feature: Monthly Readiness
  As a user
  I want a quick checklist at the turn of the month
  So that I close the previous month and set the next one up for success

  KAL-RDY-001 @automated
  Scenario: Open Monthly Readiness from the Financial Wizard
    Given I completed initial setup
    And I am on the Financial Wizard page
    When I click "Open" on the "Next month check" step
    Then I land on the Monthly Readiness page
    And I see four stages — Close last month, Confirm income, Allocate this month, Acknowledge upcoming bills

  KAL-RDY-002 @automated
  Scenario: Stage 1 — Close last month with no uncategorised transactions
    Given every transaction in last month has a category
    And I am on the Monthly Readiness page
    Then stage 1 shows "0 transactions still need a category"
    When I click "Mark closed" on stage 1
    Then stage 1 is marked as done

  KAL-RDY-003 @automated
  Scenario: Stage 1 — Close last month flags uncategorised transactions
    Given there are 3 uncategorised expense transactions in last month
    And I am on the Monthly Readiness page
    Then stage 1 shows "3 transactions still need a category"
    And I can click "Review transactions" to jump to the Transactions page

  KAL-RDY-004 @automated
  Scenario: Stage 2 — Confirm income compares expected vs actual
    Given there is an active monthly income planned transaction "Salary" of 5000
    And an actual income transaction of 5000 has landed this month
    And I am on the Monthly Readiness page
    Then stage 2 lists "Salary" with expected 5000 and actual 5000
    When I click "Confirm income" on stage 2
    Then stage 2 is marked as done

  KAL-RDY-005 @automated
  Scenario: Stage 3 — Allocate this month copies budgets forward
    Given the previous month has budgets set for categories "Food" and "Rent"
    And the current month has a budget set for "Food" but not "Rent"
    And I am on the Monthly Readiness page
    Then stage 3 shows "1 new, 1 already set"
    When I click "Copy budgets forward"
    Then the current month has budgets for both "Food" and "Rent"
    And the existing "Food" budget is preserved

  KAL-RDY-006 @automated
  Scenario: Stage 4 — Acknowledge upcoming bills
    Given there is an active monthly expense "Rent" of 2000 due this month
    And I am on the Monthly Readiness page
    Then stage 4 lists "Rent" as an unchecked upcoming bill
    When I check the "Rent" checkbox
    Then the "seen" state persists across page reloads

  KAL-RDY-007 @automated
  Scenario: All four stages complete marks the month ready
    Given I have completed stages 1, 2, 3, and 4
    And I am on the Monthly Readiness page
    Then I see "You're ready for the month"
    And the header badge reads "4 / 4 stages done"
```

## Feature: Annual Budget Planning

Planning and realization are one destination, the **Budgets** page
(`/budgets`), with three tabs: Overview, Realization (the default) and Plan.
In the scenarios below, "the Budget Plan page" means the Plan tab
(`/budgets?tab=plan`). The old `/budget-plan` address 302-redirects there for
one release.

```gherkin
Feature: Annual Budget Planning
  As a user
  I want to plan monthly spending targets for each category across the full year
  So that I have fine-grained control over my budget and can track execution

  # --- Setting up budgets ---

  KAL-BUD-001 @automated
  Scenario: Set a monthly budget for a single category
    Given there is an expense category "Food"
    And I am on the Budget Plan page for the current year
    When I click the cell for "Food" in the current month column
    And I enter "800"
    And I confirm the entry
    Then the cell shows "800" PLN for "Food" in that month

  KAL-BUD-002 @automated
  Scenario: Set the same amount for all 12 months at once
    Given there is an expense category "Transport"
    And I am on the Budget Plan page
    When I click "Set uniform amount" for "Transport"
    And I enter "300"
    And I confirm
    Then all 12 month columns for "Transport" show "300"
    And the annual total for "Transport" shows "3600"

  KAL-BUD-003 @automated
  Scenario: Set different amounts for each month manually
    Given there is an expense category "Holidays"
    And I am on the Budget Plan page
    When I set "Holidays" budget: Jan=0, Feb=0, Jul=3000, Aug=2000, Dec=1000
    And I leave all other months as 0
    Then the annual total for "Holidays" shows "6000"

  KAL-BUD-004 @automated
  Scenario: Copy previous month budget to current month
    Given there is an expense category "Food" with a budget set in January
    And I am on the Budget Plan page showing February
    When I click "Copy from previous month" for February
    Then all categories in February show the same values as January

  KAL-BUD-005 @automated
  Scenario: Budget totals update when a cell is changed
    Given "Food" has a monthly budget of "800" for all months
    And I am on the Budget Plan page
    When I change "Food" budget for July to "1200"
    Then the annual total for "Food" updates to reflect the change

  # --- Viewing execution ---

  KAL-BUD-006 @automated
  Scenario: See actual spending vs budget for the current month
    Given there are transactions in the current month
    And budget targets are set for the current month
    And I am on the Budget Plan page
    Then each category shows its actual line under its plan, month by month
    And a month that went over its budget is highlighted
    And a month that stayed inside it is not — spending as planned is not news

  KAL-BUD-007 @manual
  Scenario: View execution percentage per category
    Given there are budgets and transactions for the current month
    And I am on the Budget Plan page in "Budget vs Actual" mode
    Then each category shows an execution percentage (spent / budgeted × 100)

  # --- Navigating years and months ---

  KAL-BUD-008 @automated
  Scenario: Navigate to a previous year
    Given I am on the Budget Plan page showing the current year
    When I pick the previous year in the page's year selector
    Then the page shows the budget grid for the previous year
    And the year label updates accordingly

  KAL-BUD-009 @automated
  Scenario: Navigate to a future year to plan ahead
    Given I am on the Budget Plan page
    When I pick a later year in the page's year selector
    Then the page shows an empty or pre-filled grid for next year
    And I can enter budgets for each month

  KAL-BUD-010 @automated
  Scenario: Compare current year to previous year
    Given there are budgets set for both the current year and the previous year
    And I am on the Budget Plan page for the current year
    When I enable "Show previous year"
    Then each cell shows the current year budget and the previous year budget side by side
    And the difference (positive or negative) is displayed

  # --- Validation ---

  KAL-BUD-011 @automated
  Scenario: A negative budget amount is taken as 0
    Given I am on the Budget Plan page
    And a budget cell holds an amount
    When I enter "-100" in that cell and save
    Then the amount is taken as 0
    And 0 removes the month's budget, so the cell is empty

  # --- Realization pace ---

  KAL-BUD-012 @automated
  Scenario: A realization row explains an expected early payment
    Given rent of 2000.00 is budgeted for this month and planned once for it
    And the rent has already gone out
    When I open the Realization tab
    Then the row's bar is full, whatever the month has elapsed
    And a line under it says the money was paid in full on that date
    And the bar is never painted as an overspend

  KAL-BUD-013 @automated
  Scenario: A pace bar replaces the status word
    Given a category is budgeted for this month
    When I open the Realization tab
    Then each row ends with a bar filled to what was spent
    And a tick on the bar marks how much of the month has elapsed
    And the status word it replaced is still there on hover

  KAL-BUD-014 @automated
  Scenario: An under-budget row names the bill still to come
    Given 400.00 is budgeted for a category this month
    And a bill of 284.00 for it is due and not yet paid
    When I open the Realization tab
    Then a line under the empty bar names the amount and the date
    And the bar is empty and still reads as on track

  KAL-BUD-015 @automated
  Scenario: Budget plan row actions are reachable from the row context menu
    Given I am on the Budget Plan page for the current year
    When I right-click a category row
    Then the two row actions are offered — set from yearly, and clear the row
    And the same actions open from the row's own button, for touch

  KAL-BUD-016 @automated
  Scenario: The plan grid marks the month I am in
    Given I am on the Budget Plan page for the current year
    Then the current month's column is tinted, header and cells alike
    And the tint runs down the category's plan line and its actual line both

  KAL-BUD-017 @automated
  Scenario: The month is added up before the table, not only after it
    Given a category is budgeted 600 for a month nothing else is budgeted in, and 150 of it is spent
    When I open the Realization tab
    Then four cards above the table say planned, actual, remaining and used
      And the Total row at the foot of the table says the same planned, actual and remaining
      And the used share is 25.0% on its card and 25% in the Total row

  KAL-BUD-018 @automated
  Scenario: Planning lives on the Budgets page, and the old route redirects there
    Given I am on the Budgets page
    Then a Plan tab sits beside Overview and Realization
    When I open the Plan tab
    Then I see the annual planning grid with a row per category
    When I visit the old /budget-plan address
    Then I land on the Budgets page with the Plan tab already open

  KAL-BUD-019 @automated
  Scenario: The Budgets page opens on Realization, and the address names the tab
    When I open the Budgets page
    Then the Realization tab is open
    When I switch to another tab
    Then the address says which tab is open, so a reload comes back to it
    And the old /budget-plan address answers with a 302 to the Plan tab

  KAL-BUD-020 @automated
  Scenario: One month and year steer both Realization and Plan
    Given I am on the Realization tab
    When I pick next year and another month in the page's selector
    And I switch to the Plan tab
    Then the selector still shows that month and year
    And the Plan tab plans that year, with copy-forward aimed at that month
    When I tick a year chip on the Plan tab
    Then the page's selector and the Realization tab move to that year

  KAL-BUD-021 @automated
  Scenario: The pencil on a Realization row focuses that category's planned amount
    Given a category is budgeted for this month
    And I am on the Realization tab
    When I click the edit pencil beside the category's name
    Then the Plan tab opens with that category's amount for the month focused
    And no editor opens until I press Enter on it

  KAL-BUD-022 @automated
  Scenario: Alt and a digit switch the Budgets tabs
    Given I am on the Budgets page
    When I press Alt+3, Alt+1 and Alt+2
    Then Plan, Overview and Realization open in turn

  KAL-BUD-023 @automated
  Scenario: A small yearly total never splits into a month below zero
    Given an expense category "Drobne"
    When I split a yearly total of 0.18 over its months
    Then January to June are 0.01 and July to December 0.02
    When I split a yearly total of 0.06
    Then it is refused: the total must be at least 0.12
    And a Budget Builder line of 0.06 a year applies as 0.01 from July to December

  KAL-BUD-024 @automated
  Scenario: Clearing a plan row asks first
    Given the category "Zywnosc" is planned at 500 for this month
    And I am on the Plan tab for the current year
    When I choose "Clear all months" on its row
    Then I am asked "Clear every month of Zywnosc for this year?"
    When I cancel
    Then the row still shows 500
    When I choose "Clear all months" again and confirm
    Then the row no longer shows 500
```

## Feature: Budget Builder

The Budget Builder wizard turns a yearly plan — income, fixed bills and
variable spending — into monthly budget rows. Applying opens a diff dialog
that must be confirmed; confirming applies the plan exactly once, however
many times the dialog was opened and dismissed first.

```gherkin
Feature: Budget Builder
  As a user
  I want to apply my yearly plan to monthly budgets from one place
  So that a confirmed plan is applied exactly once

  KAL-BBD-001 @automated
  Scenario: Confirming applies the plan once even after reopening the diff
    Given a yearly plan with a variable line for an expense category
    And I am on the Budget Builder
    When I open the apply diff, dismiss it, open it again, and confirm once
    Then the plan is applied exactly once, not once per time the diff was opened
    And the category's monthly budget rows are written

  KAL-BBD-002 @automated
  Scenario: Applying the same brand-new plan twice at once writes each row once
    Given a brand-new year with no budget rows for an expense category
    And a plan that budgets 100.00 for that category every month
    When the plan is applied twice concurrently
    Then neither apply fails with a duplicate-row error
    And the category has exactly one budget row per month, each of 100.00

  KAL-BBD-003 @automated
  Scenario: A pulled subscription shows its month and its year
    Given a subscription "Domena BBD" of 120.00 every 365 days
    When I open the Budget Builder
    Then Fixed expenses shows it as a Subscription, read-only
    And it reads "10.00 / yearly" and 120.00 for the year

  KAL-BBD-004 @automated
  Scenario: Apply says when there is nothing to apply
    Given a plan with only an income line
    When I apply it
    Then I am told there is nothing to apply, and no diff opens
    Given a plan whose variable line of 1200.00 matches the budgets, 100.00 a month
    When I apply it
    Then I am told the budgets already match the plan, and no diff opens

  KAL-BBD-005 @automated
  Scenario: A line typed on the page reaches the monthly budgets
    Given an empty plan and an expense category "Paliwo BBD"
    When I add a variable line "Paliwo" of 1200 for "Paliwo BBD" and apply it
    Then the diff shows "12 new · 0 updated · 0 unchanged"
    And after I confirm, January's budget for "Paliwo BBD" is 100.00
    And the plan keeps the line

  KAL-BBD-006 @automated
  Scenario: A section's total follows the amounts as I type them
    Given income lines "Pensja" of 60000 and "Premia" of 5000
    And a fixed line "Czynsz" of 1200.50
    When the totals are asked for before anything is applied
    Then Income totals 65000.00 and Fixed expenses 1200.50
    And nothing is stored

  KAL-BBD-007 @automated
  Scenario: Applying keeps the plan's reserve lines
    Given a plan with a reserve line "Wakacje" of 3000.00
    When I add an income line on the Budget Builder and apply the plan
    Then the reserve line "Wakacje" of 3000.00 is still in the plan

  KAL-BBD-008 @automated
  Scenario: A wrong plan is refused at its line, and nothing is written
    Given a variable line whose category is gone, or is an income category
    Or a line with a blank name, or an amount below 0
    When I apply the plan
    Then I am told why at that line
    And neither the plan nor any budget row changes
    And a failure half-way through Apply leaves both as they were
```

## Feature: Budget Planning Comparisons

Planning next month should lean on evidence: last month's actuals and
the same month in previous years.

```gherkin
Feature: Budget Planning Comparisons
  As a user
  I want to see history while planning next month's category budgets
  So that my plan is grounded in what actually happens

  KAL-CMP-001 @automated
  Scenario: Planning view shows previous month actuals side by side
    Given transactions exist for the previous month
    When I plan next month's budget per category
    Then each category row shows previous month's actual spending
    And January's row shows last December's actual spending

  KAL-CMP-002 @automated
  Scenario: Planning view shows the same month in previous years
    Given budgets and transactions exist for July 2024 and July 2025
    When I plan July 2026
    Then I can see July 2024 and July 2025 actuals per category
    And the July 2026 plan stays editable

  KAL-CMP-003 @automated
  Scenario: Start from last month's plan and adjust
    Given last month has a saved budget plan
    When I choose "copy previous month" while planning
    And I adjust two category amounts
    Then the new plan is saved with my adjustments
```

## Feature: Planned and Recurring Transactions

```gherkin
Feature: Planned and Recurring Transactions
  As a user
  I want to set up recurring transactions for predictable income and expenses
  So that I can automate expected cash flows and use them in forecasting

  # --- Creating planned transactions ---

  KAL-PLN-001 @automated
  Scenario: Create a monthly recurring expense
    Given there is an account "PKO Main"
    And there is an expense category "Subscriptions"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I select type "Expense"
    And I fill in "Name" with "Netflix"
    And I fill in "Amount" with "49"
    And I select account "PKO Main"
    And I select category "Subscriptions"
    And I select frequency "Monthly"
    And I set start date to the 1st of next month
    And I click "Save"
    Then I see "Netflix" in the planned transactions list
    And it is marked as recurring monthly

  KAL-PLN-002 @automated
  Scenario: Create a weekly recurring expense
    Given there is an account "PKO Main"
    And there is an expense category "Food"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I fill in "Name" with "Weekly groceries"
    And I fill in "Amount" with "300"
    And I select account "PKO Main"
    And I select frequency "Weekly"
    And I click "Save"
    Then I see "Weekly groceries" recurring weekly in the planned transactions list

  KAL-PLN-003 @automated
  Scenario: Create a yearly recurring expense
    Given there is an account "PKO Main"
    And there is an expense category "Insurance"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I fill in "Name" with "Car insurance"
    And I fill in "Amount" with "2400"
    And I select account "PKO Main"
    And I select frequency "Yearly"
    And I click "Save"
    Then I see "Car insurance" recurring yearly in the planned transactions list

  KAL-PLN-004 @automated
  Scenario: Create a monthly income that ends on a date
    Given there is an account "PKO Main"
    And there is an income category "Salary"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I select type "Income"
    And I fill in "Name" with "Freelance contract"
    And I fill in "Amount" with "3000"
    And I select account "PKO Main"
    And I select category "Salary"
    And I select frequency "Monthly"
    And I set the start date to "2099-01-10" and the end date to "2099-06-10"
    And I click "Save"
    Then I see "Freelance contract" in the planned transactions list
    And it shows amount "+3,000.00", next occurrence "2099-01-10" and end date "2099-06-10"

  KAL-PLN-005 @automated
  Scenario: Create a recurring transaction with an end date
    Given there is an account "PKO Main"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I fill in "Name" with "Gym membership"
    And I fill in "Amount" with "120"
    And I select account "PKO Main"
    And I select frequency "Monthly"
    And I set end date to "2025-12-31"
    And I click "Save"
    Then I see "Gym membership" in the planned transactions list
    And it shows end date "2025-12-31"

  KAL-PLN-006 @automated
  Scenario: Create a recurring transfer between accounts
    Given there is an account "PKO Main"
    And there is an account "mBank Savings"
    And I am on the Planned Transactions page
    When I click "Add Planned Transaction"
    And I select type "Transfer"
    And I fill in "Name" with "Monthly savings transfer"
    And I fill in "Amount" with "500"
    And I select source account "PKO Main"
    And I select destination account "mBank Savings"
    And I select frequency "Monthly"
    And I click "Save"
    Then I see "Monthly savings transfer" in the planned transactions list
    And it shows source "PKO Main" and destination "mBank Savings"

  # --- Managing planned transactions ---

  KAL-PLN-007 @automated
  Scenario: Toggle a planned transaction inactive
    Given there is an active planned transaction "Netflix"
    And I am on the Planned Transactions page
    When I click the toggle button for "Netflix"
    Then "Netflix" is marked as inactive
    And it no longer contributes to the forecast

  KAL-PLN-008 @automated
  Scenario: Re-activate a paused planned transaction
    Given there is an inactive planned transaction "Netflix"
    And I am on the Planned Transactions page
    When I click the toggle button for "Netflix"
    Then "Netflix" is marked as active again

  KAL-PLN-009 @automated
  Scenario: Edit a planned transaction amount
    Given there is an active planned transaction "Netflix" with amount 49
    And I am on the Planned Transactions page
    When I click the edit button for "Netflix"
    And I change "Amount" to "59"
    And I click "Save"
    Then "Netflix" shows amount "59" in the planned transactions list

  KAL-PLN-010 @automated
  Scenario: Delete a planned transaction
    Given there is a planned transaction "Old subscription"
    And I am on the Planned Transactions page
    When I click the delete button for "Old subscription"
    And I confirm deletion
    Then "Old subscription" is no longer in the planned transactions list

  # --- Visibility in transactions ---
  #
  # How far ahead the ledger looks is a Settings → Features knob,
  # "Show upcoming planned transactions": Off / 7 days / 30 days,
  # defaulting to 7 days. Upcoming rows ride above the recorded ones in
  # the same chronological feed.

  KAL-PLN-011 @automated
  Scenario: Upcoming planned occurrences head the Transactions list
    Given "Show upcoming planned transactions" is set to "7 days"
    And there is an active planned weekly expense "Netflix" due in 3 days
    When I open the Transactions page
    Then I see "Netflix" above the recorded rows
    And its row is italicised and carries a "Planned" chip
    And its date cell reads "In 3 days"
    And the count under the table says no recorded transactions matched
      and one upcoming planned row did

  KAL-PLN-012 @automated
  Scenario: Upcoming planned occurrences are hidden when the setting is off
    Given there is an active planned expense "Netflix" due in 3 days
    When I set "Show upcoming planned transactions" to "Off"
    And I open the Transactions page
    Then I do not see "Netflix" in the transactions list

  KAL-PLN-021 @automated
  Scenario: The account filter applies to upcoming rows too
    Given "Show upcoming planned transactions" is set to "7 days"
    And there is an active planned expense "Netflix" on account "PKO Main" due in 3 days
    And there is an active planned expense "Spotify" on account "mBank Savings" due in 3 days
    When I open the Transactions page and filter by account "PKO Main"
    Then I see "Netflix" as an upcoming row
    And I do not see "Spotify"

  KAL-PLN-022 @automated
  Scenario: Clicking an upcoming row opens the plan behind it
    Given "Show upcoming planned transactions" is set to "7 days"
    And there is an active planned weekly expense "Netflix" due in 3 days
    When I open the Transactions page
    And I click the "Netflix" upcoming row
    Then the planned-transaction detail dialog opens
    And it offers to open the Planned Transactions page
    And the regular transaction editor does not open

  KAL-PLN-037 @automated
  Scenario: Record or skip an upcoming payment from the ledger
    Given "Show upcoming planned transactions" is set to "7 days"
    And there is an active planned weekly expense "Netflix" of 49.00 due in 3 days
    When I open the Transactions page and click the "Netflix" upcoming row
    And I click "Record it"
    Then the new-transaction form opens with 49.00, the plan's account and category
    And when I save it, the ledger shows a recorded "Netflix" row instead of the upcoming one
    When another plan's upcoming row is opened and I click "Skip this one"
    Then that upcoming row leaves the ledger and nothing is recorded

  KAL-PLN-038 @automated
  Scenario: A row that names a plan must be one of its occurrences
    Given a planned monthly expense "Czynsz" of 1500.00 on "mKonto", due on the 5th
    When a row naming that plan is saved on another account, as another type,
    Or on a day the plan does not fall on
    Then the save is refused at the field that is wrong, in my language
    And nothing is recorded, and the occurrence stays due
    When the occurrence is already recorded and another row names it
    Then the save is refused as already recorded

  KAL-PLN-025 @automated
  Scenario: An upcoming row whose plan has since been deleted says so
    Given "Show upcoming planned transactions" is set to "7 days"
    And there is an active planned weekly expense "Netflix" due in 3 days
    And I am on the Transactions page
    When the plan is deleted elsewhere
    And I click the "Netflix" upcoming row
    Then I am told the planned transaction no longer exists
    And no detail dialog stays open

  KAL-PLN-023 @automated
  Scenario: An occurrence already posted is not promised a second time
    Given there is an active planned monthly expense "Rent" of 2500 due on the 5th
    And the occurrence for the 5th has already been posted to the ledger
    When the Transactions page looks 7 days ahead from the 3rd
    Then no upcoming row for "Rent" is produced
    And the posted transaction is the only "Rent" row

  KAL-PLN-024 @automated
  Scenario: Upcoming rows are left out of the group net
    Given there is a recorded income of 9240 and a recorded expense of 128.74 this month
    And an upcoming planned expense of 2500 falls in the same month
    When the rows are grouped by month
    Then the month separator shows a net of "+9 111.26"
    And a month holding upcoming rows only shows no net at all,
      because nothing in it has moved

  # --- Forecast integration ---

  KAL-PLN-013 @manual
  Scenario: Planned transactions are included in forecast when toggled on
    Given there is an account "PKO Main"
    And there is an active planned monthly income "Salary" of 5000
    And I am on the Forecast page
    When I select account "PKO Main"
    And I enable "Include planned transactions"
    And I click "Run forecast"
    Then the forecast chart shows expected monthly salary inflows

  KAL-PLN-014 @manual
  Scenario: Forecast without planned transactions ignores them
    Given there is an active planned monthly income "Salary" of 5000
    And I am on the Forecast page
    When I disable "Include planned transactions"
    And I click "Run forecast"
    Then the forecast is based solely on historical transaction patterns

  # --- Posting due occurrences ---

  KAL-PLN-015 @automated
  Scenario: Post a single due occurrence creates a real transaction
    Given there is an account "PKO Main"
    And there is an active planned monthly expense "Netflix" of 49 starting 2025-01-15
    And today is 2025-01-20
    When I post the occurrence of "Netflix" for 2025-01-15
    Then a transaction exists for account "PKO Main" with amount 49 on 2025-01-15
    And the transaction is linked to planned transaction "Netflix"

  KAL-PLN-016 @automated
  Scenario: Post all due posts every unposted occurrence in the lookback window
    Given there is an account "PKO Main"
    And there is an active planned weekly expense "Groceries" of 300 starting 2025-01-01
    And today is 2025-01-15
    When I post all due planned occurrences with lookback 30 days
    Then 3 transactions linked to "Groceries" exist on or before 2025-01-15

  KAL-PLN-017 @automated
  Scenario: Re-posting the same occurrence is idempotent
    Given there is an account "PKO Main"
    And there is an active planned monthly expense "Rent" of 2500 starting 2025-01-01
    And today is 2025-01-10
    And the occurrence of "Rent" for 2025-01-01 has already been posted
    When I post the occurrence of "Rent" for 2025-01-01 again
    Then exactly 1 transaction linked to "Rent" on 2025-01-01 exists

  KAL-PLN-018 @automated
  Scenario: Auto-post on start is off by default
    Given I open Settings → Features
    Then the "Auto-post due planned transactions on start" switch is off

  KAL-PLN-019 @manual
  Scenario: Auto-post on start posts due occurrences once per session
    Given auto-post due on start is enabled
    And there is an unposted overdue planned expense "Netflix" of 49
    When I open the app and land on any authenticated page
    Then a transaction for "Netflix" is created
    And opening another page in the same session does not create a duplicate

  KAL-PLN-020 @automated
  Scenario: Overdue occurrences are listed in a strip above the calendar
    Given there is an unposted planned expense "Prad Zalegly" of 210
      And its occurrence fell 5 days before the first of this month
    When I open the Payment Calendar
    Then a strip above the month grid lists "Prad Zalegly"
      And the strip says the date it has been overdue since
      And the strip carries one button naming how many items are overdue
      And pressing it posts them without opening a day

  KAL-PLN-026 @automated
  Scenario: The day sheet sits beside the month rather than over it
    Given I open the Payment Calendar
    Then a day sheet is open beside the grid, showing today
      And it carries that day's In, Out and Net
    When I click another day in the month
    Then the sheet shows that day instead
      And the month grid is still fully visible
    When I close the sheet
    Then the grid has the page to itself

  KAL-PLN-027 @automated
  Scenario: A day's totals count its subscription charges
    Given a day carries a subscription charge of 12.99 and nothing else
    When I open that day's sheet
    Then the sheet says Out 12.99 and Net -12.99
      And the day's cell in the grid says the same -12.99

  KAL-PLN-028 @automated
  Scenario: The planned category list narrows to the chosen type
    Given I am adding a planned transaction
    When the type is "Expense"
    Then only expense categories are offered, not income ones
    When I change the type to "Income"
    Then the category selection is cleared
      And only income categories are offered, not expense ones

  KAL-PLN-029 @automated
  Scenario: Set the payee of an existing plan
    Given a planned expense "Czynsz Payee Edit" with no payee
      And a payee "Spółdzielnia Pod Lipami"
    When I edit the plan, pick that payee and save
    Then reopening the plan shows the payee "Spółdzielnia Pod Lipami"

  KAL-PLN-030 @automated
  Scenario: Editing a transfer plan keeps its target account
    Given a planned transfer "Przelew Cel Edit" to the account "Konto Oszczędnościowe Cel"
    When I edit the plan, change its amount to 350 and save
    Then reopening the plan still shows "Konto Oszczędnościowe Cel" as the target account

  KAL-PLN-031 @automated
  Scenario: A monthly subscription charge sits on its day of the month
    Given a monthly subscription first seen on the 8th of January three years ago
    When I open the Payment Calendar on this month
    Then its charge is on the 8th
      And not on any day from the 1st to the 7th, where 30-day steps would have drifted it

  KAL-PLN-032 @automated
  Scenario: An imported salary settles the planned one
    Given a planned income "Pensja Import E2E" of 4000 on the 10th of last month, overdue
    When I import a statement with an income of 4120 on that account on the 9th
    Then the planned income is settled by the imported row, for the 10th
      And the overdue strip no longer lists "Pensja Import E2E"
      And "Post" would not write it a second time

  KAL-PLN-033 @automated
  Scenario: An imported charge moves its subscription on
    Given a monthly subscription "NETFLIX.COM" of 43.00 expected on 2024-03-08
    When I import a statement with a NETFLIX.COM charge of 43.00 on 2024-03-08
    Then the subscription was last seen on 2024-03-08
      And it is next expected on 2024-04-08

  KAL-PLN-034 @automated
  Scenario: Skip an overdue occurrence, and undo the skip
    Given an overdue planned expense "Fryzjer Pominiecie E2E" on the 14th of last month
    When I choose Skip in its menu in the overdue strip
    Then the strip no longer lists it and no transaction is written
    When I open the 14th of last month
    Then the day sheet lists it under "Skipped"
    When I press "Undo skip"
    Then the strip lists it again
      And skipping the same occurrence twice through the API returns the same skip

  KAL-PLN-035 @automated
  Scenario: Match a subscription to charges already in the ledger
    Given a monthly subscription "Spotify" of 23.99 expected on 2024-01-05
      And SPOTIFY charges of 23.99 on 2024-01-05 and 2024-02-04 in the ledger
    When a client asks the API to match the subscription
    Then it was last seen on 2024-02-04 and is next expected on 2024-03-05

  KAL-PLN-036 @automated
  Scenario: Link an overdue item to the payment already in the ledger
    Given an overdue planned expense "Gaz Powiazanie E2E" of 180 on the 12th of last month
      And a transaction "PGNIG GAZ" of 183.40 on that account the next day
    When I choose "Link to existing…" in its menu in the overdue strip
    Then "PGNIG GAZ" is offered
    When I link it
    Then the strip no longer lists "Gaz Powiazanie E2E"

  KAL-PLN-039 @automated
  Scenario: The day sheet says how often a plan repeats and where a charge is paid from
    Given a monthly planned expense "Rata" on a day
      And a monthly subscription whose newest charge left from "Karta Wirtualna" on the same day
    When I open that day's sheet
    Then "Rata" reads its account, its category and "monthly" under its name
      And the subscription reads "Karta Wirtualna · renews monthly" under its name

  KAL-PLN-040 @automated
  Scenario: Post a whole day from its sheet
    Given today carries two due planned expenses
    When I press "Post this day" in today's sheet
    Then both are posted, and only they
      And a day with nothing due offers "Post this day" switched off
```

## Feature: Recurring Payment Detection

Planned transactions exist, but wiring real history to them is tedious.
Payments that repeat with a stable amount and cadence should be
detected and turned into planned transactions in one step — this also
feeds the forecast.

Two detectors share this feature. The subscription tracker handles the
monthly rhythm; the **unplanned expenses radar**
(`/wizard/unplanned-radar`) handles the slow one — car service,
dentist, school fees — where charges sit months or years apart and the
amount drifts.

```gherkin
Feature: Recurring Payment Detection
  As a user
  I want repeated payments detected and convertible to planned transactions
  So that my forecast reflects reality without manual bookkeeping

  KAL-REC-001 @automated
  Scenario: Detect a stable monthly payment
    Given three consecutive months contain a 49.99 payment to "Netflix"
    When I open "Detected recurring charges" on the Subscriptions panel
    Then "Netflix 49.99 monthly" is listed as a detected recurring payment

  KAL-REC-002 @automated
  Scenario: Convert a detection to a planned transaction
    Given a detected recurring payment "Netflix 49.99 monthly"
    When I click "Create planned transaction" on it
    Then a monthly planned transaction for 49.99 to "Netflix" exists
    And the detection is marked as handled

  KAL-REC-003 @automated
  Scenario: Link past transactions to the planned series
    Given a planned transaction created from a detection
    When I view the planned transaction
    Then the historical payments that produced the detection are linked to it

  KAL-REC-004 @automated
  Scenario: Amount drift is flagged
    Given a planned transaction "Netflix 49.99 monthly"
    When a new matching payment arrives at 54.99
    Then Kaleta flags the price change and offers to update the plan

  KAL-REC-005 @automated
  Scenario: Detect an irregular cost that repeats every few years
    Given a "Serwis Auto" expense of 1200.00 two years ago
    And a "Serwis Auto" expense of 1400.00 one year ago
    When I open the unplanned expenses radar
    Then "Serwis Auto" is listed as an irregular repeat cost
    And it shows 2 charges and a typical amount of 1300.00
    And its rhythm is shown as "Yearly"

  KAL-REC-006 @automated
  Scenario: Monthly charges stay out of the radar
    Given a "Kino Helios" expense of 49.99 in each of the last three months
    When I open the unplanned expenses radar
    Then "Kino Helios" is not listed — monthly charges belong to the
      subscriptions tracker

  KAL-REC-007 @automated
  Scenario: Plan an irregular cost straight from the radar
    Given "Serwis Auto" is listed on the unplanned expenses radar
    When I click "Plan it" and save the pre-filled plan
    Then a planned transaction "Serwis Auto" for 1300.00 exists
    And "Serwis Auto" is no longer listed as a radar candidate

  KAL-REC-008 @automated
  Scenario: Dismiss a radar candidate for good
    Given "Serwis Auto" is listed on the unplanned expenses radar
    When I mark it as not a repeating cost
    And I reopen the unplanned expenses radar
    Then "Serwis Auto" is not listed

  KAL-REC-009 @automated
  Scenario: Radar totals feed the irregular expenses fund
    Given "Serwis Auto" costs 1300.00 once a year
    And "Kominiarz" costs 150.00 once a year
    When I look at the irregular expenses fund line on the radar
    Then it sums their yearly estimates to 1450.00
    And it suggests setting aside 145.00 a month, a tenth of the year
    And it offers a link to Safety & Reserve Funds
```

## Feature: Subscriptions Panel

One place listing every subscription — what, how much, monthly or
yearly — instead of reconstructing it from memory.

```gherkin
Feature: Subscriptions Panel
  As a user
  I want a single panel of all my subscriptions
  So that I know what I pay for, how often, and what it sums to

  KAL-SUB-001 @automated
  Scenario: Subscriptions are listed with cadence and price
    Given subscriptions "Netflix 49.99 monthly" and "Domain 120.00 yearly" exist
    When I open the Subscriptions panel
    Then I see both with their price and billing cadence

  KAL-SUB-002 @automated
  Scenario: Panel shows the normalised monthly total
    Given subscriptions "Netflix 49.99 monthly" and "Domain 120.00 yearly"
    When I open the Subscriptions panel
    Then the total shows 59.99 per month (120.00 / 12 = 10.00 included)

  KAL-SUB-003 @automated
  Scenario: Add a subscription from a detected recurring payment
    Given a detected recurring payment "Spotify 23.99 monthly"
    When I choose "Track as subscription" on it
    Then "Spotify" appears in the Subscriptions panel

  KAL-SUB-004 @automated
  Scenario: Mark a subscription as cancelled
    Given subscription "Netflix 49.99 monthly" is tracked
    When on 2026-04-15 I mark it cancelled as of end of this month (2026-04-30)
    Then until 2026-04-30 it stays active and counts 49.99 toward the monthly total
    And from 2026-04-30 it moves to the cancelled section
    And it no longer counts toward the monthly total

  KAL-SUB-005 @automated
  Scenario: Subscriptions are organised by what you pay for
    Given a family opening the Subscriptions panel for the first time
    Then its subscription categories are Streaming, Music & audio, Software & apps, Phone & internet, News & reading, Fitness & health, Cloud & backup and Other
    And a Netflix charge filed under "Streaming" shows in a Streaming group with its total

  KAL-SUB-006 @automated
  Scenario: An unused billing-period category is retired
    Given a subscriptions tree still holding the old empty Monthly, Yearly and Other categories
    When I open the Subscriptions panel
    Then those empty categories are replaced by the purpose categories
    But a billing-period category I filed a charge under stays beside them

  KAL-SUB-007 @automated
  Scenario: Filing a subscription under a purpose child re-files its history
    Given a subscription whose past charges are uncategorised
    When I file it under a purpose child and confirm the move
    Then its matching charges in the detector window move to that child
    And a dry run first reports how many charges would move

  KAL-SUB-008 @automated
  Scenario: A known merchant suggests its purpose
    Given the recurring-charge detector surfaced a Spotify candidate
    When I open the track dialog
    Then "Music & audio" is pre-selected as its purpose
    And an unknown merchant leaves the purpose unset

  KAL-SUB-009 @automated
  Scenario: Budget builder projects a subscription like the panel
    Given a yearly subscription "Domain 120.00 yearly"
    When the budget builder projects its monthly cost
    Then it shows 10.00 per month, the same twelfth the panel uses

  KAL-SUB-010 @automated
  Scenario: A due cancellation settles without opening the Subscriptions panel
    Given subscription "Netflix 49.99 monthly" is tracked
    And on 2026-04-15 it was cancelled as of 2026-04-30
    When the settlement scheduler runs on 2026-04-30 without the panel being opened
    Then the subscription moves to the cancelled section
    And a reader filtering on active subscriptions no longer sees it

  KAL-SUB-011 @automated
  Scenario: Subscription cadence can be changed to any whole number of days
    Given a subscription "Disney+" of 49.99 every 30 days
    When I edit it to amount 599.90 and cadence 365 and save
    Then no warning is shown
    And the subscription is listed as yearly
    And the monthly total shows 49.99

  KAL-SUB-012 @automated
  Scenario: A mute lasts one cycle
    Given subscription "Siłownia 99.00 every 30 days" is tracked
    When I mute it for one cycle
    Then it is muted until 30 days from today
    And from that day it is active again without my reactivating it
```

---

# Workflow 4 — Annual cycle

Once a year: review, fund the irregular expenses, plan the gifts.

## Feature: Annual Review

Once a year the whole setup deserves a look: category budgets for the
new year, subscriptions worth keeping, irregular items to fund.

```gherkin
Feature: Annual Review
  As a user
  I want a guided yearly review
  So that I plan the coming year in one sitting

  KAL-ANR-001 @automated
  Scenario: Annual review summarises the closing year
    Given a year of transactions and budgets exists
    When I start the Annual Review
    Then I see per-category totals of plan vs actual for the year

  KAL-ANR-002 @automated
  Scenario: Carry budgets into the next year with adjustments
    Given the Annual Review shows this year's category budgets
    When I carry them into next year and raise "Insurance" by 10%
    Then next year's budget plan is created with the adjustment

  KAL-ANR-003 @automated
  Scenario: Review subscriptions and irregular items
    Given tracked subscriptions and irregular fund items exist
    When I reach the review's commitments step
    Then each subscription and irregular item asks for keep / adjust / drop

  KAL-ANR-004 @automated
  Scenario: Dropping a commitment asks first; keeping one saves nothing
    Given a tracked subscription "Gazeta" in the review's commitments step
    When I choose "Drop" for it and then cancel the question
    Then "Gazeta" is still listed and still active
    When I choose "Drop" again and confirm
    Then "Gazeta" is cancelled as of today and leaves the list
    And choosing "Keep" only marks a commitment as kept on the page, which says so
```

## Feature: Pay Yourself a Salary

Irregular income (freelance, contracting, commission) is smoothed into
one fixed monthly transfer. The proposal looks at recent **complete**
months only — the running month is always partial — and defaults to the
worst of them, so a lean month is already priced in. Everything a month
earns above the salary accumulates as a buffer.

```gherkin
Feature: Pay Yourself a Salary
  As a freelancer with irregular income
  I want a safe fixed monthly salary derived from my worst recent month
  So that my budget stops swinging with my invoices

  KAL-SAL-001 @automated
  Scenario: Proposal is the worst month of the window
    Given income of 6000.00, 9000.00, 4000.00 and 12000.00 over the last four complete months
    When I open the Pay yourself a salary panel
    Then the proposed monthly salary is 4,000.00
    And the panel shows a worst month of 4,000.00 and a best month of 12,000.00

  KAL-SAL-002 @automated
  Scenario: Buffer accumulates the surplus above the salary
    Given income of 6000.00, 9000.00, 4000.00 and 12000.00 over the last four complete months
    When I open the Pay yourself a salary panel
    Then the buffer after the final month is 15,000.00

  KAL-SAL-003 @automated
  Scenario: Overriding the proposal replays the buffer
    Given income of 6000.00, 9000.00, 4000.00 and 12000.00 over the last four complete months
    And the Pay yourself a salary panel proposes 4,000.00
    When I override the monthly salary with 5000.00
    Then the buffer after the final month is 11,000.00

  KAL-SAL-004 @automated
  Scenario: Accepting the proposal creates a monthly planned transfer
    Given income of 6000.00, 9000.00, 4000.00 and 12000.00 over the last four complete months
    And the panel proposes 4,000.00 from my business account to my personal account
    When I create the salary transfer
    Then a monthly planned transaction of 4,000.00 exists on the business account
    And it appears in the Payment Calendar

  KAL-SAL-005 @automated
  Scenario: Too little history shows a hint instead of a proposal
    Given income in only two complete months
    When I open the Pay yourself a salary panel
    Then no salary is proposed
    And the panel explains that at least 3 complete months of income are needed

  KAL-SAL-006 @automated
  Scenario: Posting the salary transfer moves money between both accounts
    Given a salary plan of 4,000.00 from my business account to my personal account
    When the salary transfer is posted for a month
    Then the business account balance falls by 4,000.00
    And the personal account balance rises by 4,000.00
    And net worth is unchanged because the money stayed in my own accounts
```

## Feature: Irregular Expenses Fund

Yearly and surprise costs (car insurance, property tax, a heating
underpayment) are paid from a dedicated fund. Each yearly item's cost is
divided by 10 — not 12 — because it is always more expensive than last
time, and the surplus also covers rises and contingencies.

```gherkin
Feature: Irregular Expenses Fund
  As a user
  I want a fund fed monthly that covers irregular yearly costs
  So that an insurance bill or tax never surprises my monthly budget

  KAL-IRR-001 @automated
  Scenario: Define an irregular yearly item
    Given I am on the Irregular Fund page
    When I add item "Car insurance" with yearly amount 1200.00
    Then the item appears with a monthly contribution of 120.00 (1200 / 10)

  KAL-IRR-002 @automated
  Scenario: Fund shows the total monthly contribution
    Given items "Car insurance 1200.00" and "Property tax 600.00" exist
    When I open the Irregular Fund page
    Then the required monthly contribution shows 180.00

  KAL-IRR-003 @automated
  Scenario: Monthly contribution is a planned transfer
    Given the fund's monthly contribution is 180.00
    When I accept the suggested funding plan
    Then a monthly planned transfer of 180.00 to the fund account exists
    And posting it puts the 180.00 on the fund account

  KAL-IRR-004 @automated
  Scenario: Pay an item from the fund
    Given the fund holds 1500.00 and item "Car insurance" is due
    When I record the 1250.00 insurance payment from the fund account
    Then the payment is linked to the "Car insurance" item
    And the fund balance shows 250.00

  KAL-IRR-005 @automated
  Scenario: Unplanned expense covered by the fund
    Given the fund holds 800.00
    When I record a 300.00 "heating underpayment" from the fund
    Then the expense is marked as unplanned within the fund history
    And the fund balance shows 500.00

  KAL-IRR-006 @automated
  Scenario: Re-planning after the contribution changes refreshes the one transfer
    Given a monthly funding transfer of 180.00 is already planned for the fund
    And the fund's monthly contribution has risen to 240.00
    When I accept the suggested funding plan again
    Then the one planned transfer now reads 240.00
    And no second transfer is planned

  KAL-IRR-007 @automated
  Scenario: The fund's items are grouped by top-level category
    Given items "Car insurance 1500.00" due in March under "Insurance → Car"
    And "Home insurance 900.00" due in December under "Insurance → Home"
    And "Dentist 600.00" without a category
    And today is 2026-11-15
    When I open the Irregular Fund page
    Then an "Insurance" group shows 2 items, 2400.00 a year, 240.00 a month, next due December
    And "Dentist" sits in the "Other" group
    And the gifts total is a group of its own
    And the groups' monthly sums add up to the fund's monthly total
    When I collapse the "Insurance" group and reload the page
    Then the "Insurance" group stays collapsed

  KAL-IRR-008 @automated
  Scenario: The unplanned radar skips a cost the fund already saves for
    Given a yearly expense to payee "Serwis Auto" that the radar would offer
    And the irregular fund has an item named "Serwis auto"
    When the radar looks for unplanned expenses
    Then it does not offer "Serwis Auto"

  KAL-IRR-009 @automated
  Scenario: A yearly subscription is suggested as a fund item
    Given an active subscription "Cloud backup" of 300.00 every 365 days, next on 2027-03-10
    When I open the primary Irregular Fund page
    Then "Cloud backup" is suggested at 300.00 a year, 30.00 a month, due in March
    And a 360-day subscription of 300.00 is suggested at 300.00, a 730-day one of 600.00 at 300.00
    And monthly, cancelled, cancelled-for-later and muted subscriptions are not suggested
    And another irregular fund gets no suggestions

  KAL-IRR-010 @automated
  Scenario: A yearly or slower planned expense is suggested as a fund item
    Given a yearly planned expense of 1200.00
    And a planned expense of 1200.00 every 2 years
    When I open the primary Irregular Fund page
    Then they are suggested at 1200.00 and 600.00 a year
    And monthly, ended, inactive and income plans are not suggested
    And a plan paid to the payee of an active subscription is not suggested twice

  KAL-IRR-011 @automated
  Scenario: Accept, link or dismiss a suggested item
    Given "Cloud backup" is suggested at 300.00 a year
    When I accept it
    Then an item "Cloud backup" of 300.00 a year is linked to the subscription
    And the fund's monthly total rises by 30.00
    And the suggestion is gone from every fund
    And the subscription itself is unchanged
    And the annual review lists the subscription once
    And adjusting the subscription in the annual review updates the item
    When I dismiss another suggestion
    Then it stays hidden, even after its price changes

  KAL-IRR-012 @automated
  Scenario: An archived fund opens read only
    Given the irregular fund "Wydatki nieregularne" is archived with item "Dentist 600.00"
    When I open its page
    Then I see its balance, its items and its history
    And it says the fund is archived
    And nothing on the page adds, changes, deletes or records anything
    And the API refuses every change to the fund's items, payments and transfer

  KAL-IRR-013 @automated
  Scenario: Deleting a fund item asks first
    Given the fund has item "Car service 400.00"
    When I delete the item and cancel the question
    Then the item is still there
    When I delete it again and confirm
    Then the item is gone
```

## Feature: Gift Planning

A yearly grid: one row per person, one column per occasion, an amount in each
cell, with totals per person, per occasion and for the year. The year's total
feeds the Irregular Expenses Fund, so Christmas never raids December's budget.

```gherkin
Feature: Gift Planning
  As a user
  I want to plan gifts per person and occasion for the year
  So that gift money is saved up ahead of time

  KAL-GFT-001 @automated
  Scenario: Maintain the gift grid
    Given I am on the Gifts page
    And the grid has the default occasions "Birthday", "Name day", "Christmas",
      "Easter", "St Nicholas' Day" and "Other"
    When I add the people "Mama" and "Tata"
    And I type Mama — Birthday 200.00, Mama — Christmas 150.00
      and Tata — Christmas 100.00
    Then Mama's row totals 350.00 and Tata's 100.00
    And the Christmas column totals 250.00
    And the year's gifts total shows 450.00

  KAL-GFT-002 @automated
  Scenario: This year's gift total feeds the irregular fund
    Given this year's gift grid totals 350.00
    When I open the Irregular Fund page
    Then a "Gifts" item with yearly amount 350.00 is included
    And last year's grid does not count

  KAL-GFT-003 @automated
  Scenario: Mark a gift as bought
    Given gift "Mum — Birthday — 200.00" is planned for this year
    When I link a 189.99 transaction to that cell
    Then the cell shows "Bought 189.99" and keeps its planned 200.00

  KAL-GFT-004 @automated
  Scenario: A new year starts as a copy of the last
    Given 2041 has Mama — Birthday 200.00, Mama — Christmas 150.00
      and Tata — Christmas 100.00
    And 2042 has no gifts
    When I open 2042 and choose "Copy from 2041"
    Then 2042's gifts total shows 450.00
    And no cell of 2042 is marked bought, even where 2041's was

  KAL-GFT-005 @automated
  Scenario: Add an occasion
    Given Mama — Birthday 200.00 is planned
    When I add the occasion "Rocznica ślubu"
    Then a "Rocznica ślubu" column appears, empty, with a total of 0.00
    And the year's gifts total stays 200.00

  KAL-GFT-006 @automated
  Scenario: Remove a person from the grid
    Given this year's grid has Mama — Birthday 200.00, Babcia — Birthday 100.00
      and Babcia — Christmas 350.00
    And nothing of Babcia's is marked bought
    When I choose "Remove from the grid" for Babcia
    Then the dialog says it takes 450.00 off the plan
    When I confirm
    Then Babcia's row is gone, also after a reload
    And the year's gifts total, and the irregular fund's "Gifts" line, drop
      from 650.00 to 200.00

  KAL-GFT-007 @automated
  Scenario: Bought gifts and past years survive a removal
    Given Babcia — Birthday 100.00 is marked bought this year
    And Babcia — Christmas 350.00 is planned this year and next year
    And Babcia — Christmas 80.00 was planned last year
    When I remove Babcia from the grid
    Then this year's grid still shows Babcia with only the bought 100.00
    And the expense stays linked to that gift
    And next year's grid no longer shows Babcia
    And last year's grid still shows Babcia — Christmas 80.00
    And removing an occasion follows the same rule

  KAL-GFT-008 @automated
  Scenario: Emptying a gift asks first
    Given Mum — Birthday 200.00 is planned this year, with a note
    When I clear the amount of Mum — Birthday and leave the cell
    Then I am asked whether to delete that gift with its note
    When I cancel
    Then the cell shows 200.00 again and the year's total stays 200.00
    When I clear it again and confirm
    Then the cell is empty, the year's total shows 0.00, also after a reload
    And an expense that paid for it stays in the ledger, unlinked
```

---

# Workflow 5 — Funds and goals

The second budgeting dimension besides categories: money set aside on purpose.

## Feature: Savings Goals (Skarbonki)

The second kind of budget besides categories: money set aside toward a
concrete goal — holidays, a new laptop.

```gherkin
Feature: Savings Goals (Skarbonki)
  As a user
  I want piggy-bank style goals with targets and progress
  So that saving for holidays is visible and deliberate

  KAL-GOL-001 @automated
  Scenario: Create a savings goal
    Given an empty account "Konto wakacyjne"
    And I am on Safety & Reserve Funds filtered to "Goals"
    When I add goal "Holidays 2027" with target 6000.00 by 2027-06-01 backed by "Konto wakacyjne"
    Then the goal appears with 0% progress

  KAL-GOL-002 @automated
  Scenario: Contribute to a goal
    Given goal "Holidays 2027" with target 6000.00 backed by an empty account
    When I record a 500.00 contribution to it from "PKO Main"
    Then the goal shows 500.00 saved and 8% progress
    And "PKO Main" holds 500.00 less

  KAL-GOL-003 @automated
  Scenario: Pace hint against the target date
    Given goal "Holidays 2027" is 500.00 of 6000.00 with 11 months left
    When I view the goal
    Then I see the required monthly pace of 500.00 to reach the target

  KAL-GOL-004 @automated
  Scenario: Close a goal and release the money
    Given goal "Holidays 2027" has reached its target with money from "PKO Main"
    When I close the goal
    Then its balance is released back to "PKO Main"
    And the goal moves to the archive
```

## Feature: Reserve Funds

Two non-negotiable safety nets: emergency cash at home (2–5k zł) and a
security fund covering at least 3 months of living costs.

```gherkin
Feature: Reserve Funds
  As a user
  I want my emergency cash and security fund tracked against targets
  So that I always know whether my safety nets are intact

  KAL-FND-001 @automated
  Scenario: Track emergency cash at home
    Given a cash account "Emergency cash" marked as a reserve with target 3000.00
    When I open the Reserves panel
    Then I see its balance against the 3000.00 target

  KAL-FND-002 @automated
  Scenario: Security fund target derives from real spending
    Given my average monthly expenses over the last 12 months are 5200.00
    And an account "Security fund" is marked as a 3-month reserve
    When I open the Reserves panel
    Then its target shows 15600.00

  KAL-FND-003 @automated
  Scenario: Warning when a reserve falls below target
    Given "Emergency cash" holds 1800.00 against a 3000.00 target
    When I open the dashboard
    Then I see a warning that the reserve is below target

  KAL-FND-004 @automated
  Scenario: Switching the fund type back to Emergency restores its fields
    Given the New reserve fund dialog is open on the Emergency type
    When I switch the fund type to Irregular and back to Emergency
    Then the "months of coverage" input and the derive-target switch are shown again

  KAL-FND-005 @automated
  Scenario: A wizard action opens the funds page at its fund
    Given "Emergency cash" holds 500.00 against a 3000.00 target
    When I follow the dashboard's below-target action for it
    Then the Safety & Reserve Funds page scrolls to "Emergency cash"
    And its card is marked, and no other card

  KAL-RSV-001 @automated
  Scenario: Toggle switches the funds to the reservoir layout
    Given a reserve fund holding 1500.00 against a 3000.00 target
    When I switch the fund layout from Bars to Reservoirs
    Then the fund's card shows a reservoir filled to 50%
    And the card's progress bar is gone
    And switching back to Bars shows the progress bar again

  KAL-RSV-002 @automated
  Scenario: A fund at its target shows a full reservoir
    Given a reserve fund holding 3000.00 against a 3000.00 target
    When I open the funds in the reservoir layout
    Then its reservoir is full at 100%

  KAL-RSV-003 @automated
  Scenario: An overfunded fund shows the overflow state
    Given a reserve fund holding 3900.00 against a 3000.00 target
    When I open the funds in the reservoir layout
    Then its reservoir shows the overflow state at "130% — over target"

  KAL-RSV-004 @automated
  Scenario: A fund with no target degrades to the empty reservoir
    Given a reserve fund with a 0.00 target
    When I open the funds in the reservoir layout
    Then its reservoir is empty and reads "No target or backing account"
```

---

# Workflow 6 — Insight

Why the data is collected at all: seeing where the money stands and where it is heading.

## Feature: Account Balance Forecast

```gherkin
Feature: Account Balance Forecast
  As a user
  I want to forecast future account balances based on history and planned transactions
  So that I can anticipate shortfalls or surpluses and plan ahead

  # --- Single-account forecast ---

  KAL-FCT-001 @automated
  Scenario: Run a 30-day forecast for a single account
    Given there is an account "PKO Main" with at least 90 days of transaction history
    And I am on the Forecast page
    When I select account "PKO Main"
    And I set horizon to "30 days"
    Then I see a chart with historical balance and a predicted balance line
    And the predicted balance at the horizon is displayed
    And a shaded confidence interval surrounds the prediction

  KAL-FCT-002 @automated
  Scenario: Run a 90-day forecast for a single account
    Given there is an account "PKO Main" with sufficient history
    And I am on the Forecast page
    When I select account "PKO Main"
    And I set horizon to "90 days"
    Then the forecast chart extends 90 days past the last balance it knows

  # --- Multi-account forecast ---

  KAL-FCT-003 @automated
  Scenario: Run a forecast for all accounts combined
    Given there are accounts "PKO Main", "mBank Savings", and "Cash"
    And I am on the Forecast page
    When I select "All accounts"
    And I set horizon to "30 days"
    Then the forecast chart is titled for all accounts together
    And all four figures are shown for that selection

  KAL-FCT-004 @manual
  Scenario: Run a forecast for a selected subset of accounts
    Given there are accounts "PKO Main", "mBank Savings", and "Cash"
    And I am on the Forecast page
    When I select accounts "PKO Main" and "mBank Savings"
    And I click "Run forecast"
    Then the forecast shows the combined balance of the two selected accounts only

  # --- Planned transaction toggle ---

  KAL-FCT-005 @manual
  Scenario: Forecast includes planned transactions when toggled on
    Given there is an account "PKO Main" with history
    And there is an active planned monthly expense "Rent" of 2000
    And I am on the Forecast page
    When I select account "PKO Main"
    And I enable "Include planned transactions"
    And I click "Run forecast"
    Then monthly rent deductions are visible as markers on the forecast chart
    And the predicted balance reflects the recurring expense

  KAL-FCT-006 @manual
  Scenario: Forecast ignores planned transactions when toggled off
    Given there is an account "PKO Main" with history
    And there is an active planned monthly expense "Rent" of 2000
    And I am on the Forecast page
    When I select account "PKO Main"
    And I disable "Include planned transactions"
    And I click "Run forecast"
    Then rent deductions are not marked on the chart
    And the prediction is based on historical patterns only

  # --- Edge cases ---

  KAL-FCT-007 @automated
  Scenario: Warning shown when history is insufficient
    Given there is an account "New Account" with only 7 days of transactions
    And I am on the Forecast page
    When I select account "New Account"
    Then I see a warning "Insufficient history for a reliable forecast"
    And no chart is displayed

  KAL-FCT-008 @manual
  Scenario: Forecast shows balance reaching zero alert
    Given there is an account "PKO Main" with a low balance and regular expenses
    And I am on the Forecast page
    When I run the forecast
    And the predicted balance crosses zero within the forecast horizon
    Then the chart highlights the date the balance is predicted to reach zero
    And I see a warning "Balance may reach zero on [date]"

  KAL-FCT-009 @automated
  Scenario: Fallback projection when Prophet is not installed
    Given Kaleta is installed without the optional forecast extra
    And I am on the Forecast page
    Then a footnote under the chart title says the simple projection is in use
    And a link to install instructions is visible
    And the Prophet-only preset selector is hidden
    And I see a chart with historical balance and a predicted balance line
    And a shaded confidence interval surrounds the prediction

  # --- Runs on load (artboard 3a) ---

  KAL-FCT-010 @automated
  Scenario: The forecast page shows a baseline without pressing Run
    Given there is an account with sufficient history
    When I open the Forecast page
    Then a chart and its four figures appear without my clicking anything
    And there is no Run button, because every change runs the forecast again
    # With the slow Prophet model a change waits for "Re-run" instead (KAL-FCT-012).

  KAL-FCT-011 @automated
  Scenario: The figures include the scenario shifts the chart draws
    Given I am on the Forecast page with a chart on screen
    When a what-if scenario adds 5000.00 on a date before the horizon
    Then the predicted figure is 5000.00 higher
    And the change figure is 5000.00 higher
    And the confidence is unchanged, because the interval moved with the line
    When I remove the scenario
    Then every figure is what it was

  KAL-FCT-012 @planned
  Scenario: A slow forecaster asks before spending a run
    # Implemented, but not yet verified by hand: this needs an environment
    # with the optional Prophet extra installed. Retag @manual after the
    # owner's pass.
    Given Kaleta is installed with the optional Prophet extra
    And I am on the Forecast page with a chart on screen
    When I change the account or the horizon
    Then the chart on screen still answers the previous selection
    And a hint says the controls changed and Re-run will apply them
    And the Re-run button is raised
    When I change the control back to what the chart answers
    Then the hint and the raised button go away
    When I instead press Re-run
    Then the chart and its four figures answer the new selection

  KAL-FCT-013 @automated
  Scenario: A what-if never waits for a re-run
    Given I am on the Forecast page with a chart on screen
    When I add a what-if scenario
    Then the figures move without my pressing anything
    And the loading skeleton never appears, because no forecast was run

  KAL-FCT-014 @automated
  Scenario: The balance's history ends today; a transaction dated ahead moves the forecast
    Given an account with 20 days of transactions
    And an expense of 500.00 dated 3 days from today
    When the forecast is drawn
    Then the actual line ends today, at today's balance, which the expense does not change
    And every predicted day from the expense's date on is 500.00 lower, and no day before it
    And the dashboard, the wizard and GET /forecast/balance forecast the same way

  KAL-FCT-015 @automated
  Scenario: A model that gives no answer is not called a short history
    Given an account with 20 days of transactions
    And the forecast model gives no answer
    When I open the Forecast page
    Then I see "The forecast model gave no answer. Try again later." in place of the chart
    And no figures are shown, and no toast
    And the API answers 503 forecast_unavailable
```

## Feature: What-if Scenarios

```gherkin
Feature: What-if Scenarios
  As a user
  I want to lay changes over my balance forecast
  So that I can answer "can I afford this?" without a spreadsheet

  # The panel is deltas on top of the forecast, not a second forecaster:
  # the baseline is whatever Forecast draws for the same account and
  # horizon, and every figure below reads "before → after" against it.

  KAL-WIF-001 @automated
  Scenario: An income drop shifts the projected balance
    Given there is an account with enough history to forecast
    And I am on the What-if scenarios page for that account
    When I add an income change of "-30" percent starting today
    Then the projected balance at the horizon is lower than the baseline
    And the monthly cashflow figure is negative, read against this
      account's own income rather than the household total

  KAL-WIF-002 @automated
  Scenario: A one-off purchase shows the runway before and after
    Given there is an account with enough history to forecast
    And an emergency fund with money in it
    And I am on the What-if scenarios page for that account
    When I add a one-off amount of "-50000" today
    Then the emergency fund runway is shown as months before and months after
    And the runway after is shorter than the runway before

  KAL-WIF-003 @automated
  Scenario: A new recurring expense moves the first-negative marker
    Given there is an account whose balance stays positive over the horizon
    And I am on the What-if scenarios page for that account
    Then the verdict says the balance stays positive
    When I add a recurring amount of "-4000" monthly starting today
    Then the verdict names the date the balance runs out

  KAL-WIF-004 @automated
  Scenario: The panel works without the optional Prophet extra
    Given Kaleta is installed without the Prophet extra
    And there is an account with enough history to forecast
    When I open the What-if scenarios page
    Then the baseline chart and the verdict appear
    And nothing asks me to install a forecaster

  KAL-WIF-005 @automated
  Scenario: Removing a change restores the baseline exactly
    Given I am on the What-if scenarios page with a verdict on screen
    When I add a one-off amount of "-1000" today
    Then the projected balance is exactly 1000.00 lower than the baseline
    When I remove that change
    Then the projected balance is the baseline again

  KAL-WIF-006 @automated
  Scenario: Scenarios are not saved
    # Session-only in v1 by design; a saved-scenarios table is a follow-up.
    Given I have built a scenario with several changes
    When I leave the page and come back
    Then the change list is empty and the verdict is the plain baseline

  KAL-WIF-007 @automated
  Scenario: Income cannot be cut by more than all of it
    Given I am on the What-if scenarios page with a verdict on screen
    When I add an income change of "-150" percent
    Then the change is refused with a message in my own language
    And the change list is still empty
```

## Feature: Credit Calculator

The calculator works out a loan that is not saved anywhere: equal installments
(an annuity) or decreasing ones, with an optional extra payment each month. The
server computes it in `Decimal`; each month is rounded to the grosz and the totals
add up those months. The schedule starts in the current month.

```gherkin
Feature: Credit Calculator
  As a user
  I want to calculate loan repayment schedules
  So that I can understand total costs and compare equal and decreasing installments

  # --- Equal installments ---

  KAL-CRD-001 @automated
  Scenario: Calculate a consumer loan with equal installments
    Given I am on the Credit Calculator page
    When I choose "Equal installments (annuity)"
    And I fill in a loan of "30000" at "9.5" percent for "36" months
    And I click "Calculate"
    Then the monthly payment is "960.99 PLN"
    And the total interest is "4,595.58 PLN"
    And the total cost is "34,595.64 PLN", the rounded payments added up
    And the loan term is "3y"

  KAL-CRD-002 @automated
  Scenario: A car loan's payment schedule
    Given I am on the Credit Calculator page
    When I work out "80000" at "7.99" percent for "60" months with equal installments
    Then the monthly payment is "1,621.73 PLN"
    And the payment schedule has the columns "#", "Date", "Payment", "Principal", "Interest" and "Balance"
    And its first row is month 1 of this month: "1,621.73", "1,089.06", "532.67" and "78,910.94 PLN" left

  KAL-CRD-003 @automated
  Scenario: A mortgage over thirty years
    Given I am on the Credit Calculator page
    When I work out "500000" at "6.5" percent for "360" months with equal installments
    Then the monthly payment is "3,160.34 PLN"
    And the total interest is "637,722.28 PLN" and the total cost "1,137,722.40 PLN"
    And the loan term is "30y"
    And I see the payment schedule

  # --- Decreasing installments ---

  KAL-CRD-004 @automated
  Scenario: Equal, then decreasing installments of the same loan
    Given I have worked out "100000" at "8.0" percent for "120" months with equal installments
    And the monthly payment is "1,213.28 PLN" with "45,593.04 PLN" of interest
    When I choose "Decreasing installments" and click "Calculate"
    Then the first and last payments are "1,500.00 PLN → 838.89 PLN"
    And the total interest is "40,333.34 PLN" and the total cost "140,333.33 PLN"
    And no single monthly payment is shown

  # --- Overpayment ---

  KAL-CRD-005 @automated
  Scenario: A monthly overpayment shortens the loan
    Given I am on the Credit Calculator page
    When I work out "500000" at "6.5" percent for "360" months with an extra "500" each month
    Then I read "Save 225,191.78 PLN in interest · finish 9y 2m earlier"
    And the figures above stay those of the loan without the overpayment
    And the schedule gains an "Extra" column, with "500.00 PLN" in its first month

  KAL-CRD-006 @automated
  Scenario: The last overpayment is only what is left
    Given I am on the Credit Calculator page
    When I work out "12000" at "6" percent for "12" months with decreasing installments
    And an extra "5500" each month
    Then the schedule has two months
    And the second pays "1,027.50 PLN" with an extra "4,500.00 PLN", leaving "0.00 PLN"
    And I read "Save 302.50 PLN in interest · finish 10 months earlier"

  # --- Validation ---

  KAL-CRD-007 @automated
  Scenario: Cannot calculate without an amount
    Given I am on the Credit Calculator page with its sample loan worked out
    When I leave "Loan Amount" empty
    And I click "Calculate"
    Then I see a validation error on "Loan Amount"
    And no result is shown

  KAL-CRD-008 @automated
  Scenario: A loan at 0 percent is split into equal parts
    Given I am on the Credit Calculator page
    When I work out "12000" at "0" percent for "12" months with equal installments
    Then the monthly payment is "1,000.00 PLN" and the total interest "0.00 PLN"
    When I change the rate to "50.5"
    Then I see a validation error on the rate: from 0 to 50
```

## Feature: Credit Cards and Loans

The Credit page keeps a profile beside a CREDIT account: a card's limit and
due day, or a loan's contract. Amounts owed come from the account's ledger;
a loan's remaining balance comes from its schedule.

```gherkin
Feature: Credit Cards and Loans
  As a user
  I want to see what I owe on each card and loan
  So that I know what to pay and when

  KAL-CRD-009 @automated
  Scenario: Add a card to a credit account that already has transactions
    Given a credit account with expenses and no card profile
    When I add a card choosing that account
    Then the Credit page shows the account's amount owed and utilization
    And no new account exists

  KAL-CRD-010 @automated
  Scenario: Move a card's profile to the account with the transactions
    Given a card whose profile sits on an empty credit account
    When I move the profile to the credit account with the transactions
    Then the card shows that account's amount owed

  KAL-CRD-011 @automated
  Scenario: Add a credit card
    Given I have no credit cards
    Then the Credit page says that there are none yet
    When I add a card "Karta" with limit 5000 and 1250 owed, due on the 25th
    Then the card shows "1,250.00 / 5,000.00 PLN owed" and 25% utilization
    And its minimum payment is 30.00 PLN, the floor, because 2% of 1250 is less
    And it shows the next 25th as its due date, "Due soon" within five days of it

  KAL-CRD-012 @automated
  Scenario: Add a loan and read its schedule
    Given I have no loans
    Then the Loans tab says that there are none yet
    When I add a loan of 12000 at 6% for 12 months, started three months ago
    Then the loan shows "1,032.80 PLN / month" and month 3 of 12
    And its remaining balance by schedule is 9,066.99 PLN
    When I open its schedule
    Then I see its first 6 months and "+ 6 more rows"

  KAL-CRD-013 @automated
  Scenario: A card goes only on a credit account without a card or a loan
    Given a credit account "Karta" with a card and a checking account "Konto osobiste"
    When I add a card choosing "Karta"
    Then I am told that "Karta" has a card or a loan already
    When I add a card choosing "Konto osobiste"
    Then I am told that "Konto osobiste" is not a credit account
    And a card that I add with a new account is saved with its account, or neither is

  KAL-CRD-014 @automated
  Scenario: How much of a card's limit is used
    Given cards with a limit of 1000
    Then a card owing 299.00 shows low use, in green
    And cards owing 300.00 and 699.99 show medium use, in amber
    And a card owing 700.00 or more shows high use, in red

  KAL-CRD-015 @automated
  Scenario: Change a card's terms
    Given a card with a limit of 5,000.00, statement day 10, due day 25 and APR 20.00%
    When I edit it to a limit of 8,000.00, statement day 5, due day 20, APR 18.50%
      and a minimum payment of at least 50.00
    Then the card shows the new limit, days, APR and minimum
      And it stays on the same account
```

## Feature: Debt Tracking

Money lent to people gets lost in general transactions. A dedicated
panel tracks who owes what, with entries linked to the regular ledger.

```gherkin
Feature: Debt Tracking
  As a user
  I want a panel of personal debts linked to my transactions
  So that lending money does not mean losing track of it

  KAL-DBT-001 @automated
  Scenario: Record money lent to a person
    Given I am on the Debts panel
    When I record lending 400.00 to "Marek" linked to yesterday's transfer
    Then "Marek" shows an outstanding balance of 400.00

  KAL-DBT-002 @automated
  Scenario: Panel shows balance per person
    Given "Marek" owes 400.00 and I owe "Ania" 150.00
    When I open the Debts panel
    Then I see +400.00 for "Marek" and -150.00 for "Ania"

  KAL-DBT-003 @automated
  Scenario: Repayment reduces the balance
    Given "Marek" owes 400.00
    When I link an incoming 250.00 transaction as his repayment
    Then "Marek" shows an outstanding balance of 150.00

  KAL-DBT-004 @automated
  Scenario: Lent money is not an expense
    Given a 400.00 transfer recorded as a loan to "Marek"
    When I open the monthly spending summary
    Then the 400.00 is shown under loans, not regular expenses

  KAL-DBT-005 @automated
  Scenario: Lent money is excluded from budget actuals and income baselines
    Given this month I earn 3000.00 salary and spend 120.00 on groceries
    And I lend 400.00 to "Marek", linked to a grocery-category transfer
    And I borrow 900.00 from "Ania", linked to an incoming transaction
    When the app reads actuals and baselines across its panels
    Then the groceries budget actuals show 120.00, not 520.00 — the loan is not spending
    And the salary income baseline for the month shows 3000.00, not 3900.00 — the borrowing is not income
    And the safety-fund 3-month burn rate is 40.00 (120.00 ÷ 3), the loan excluded
    And the what-if 3-month income baseline is 1000.00 (3000.00 ÷ 3), the borrowing excluded

  KAL-DBT-006 @automated
  Scenario: Removing a repayment asks first
    Given "Marek" owes 400.00 and repaid 100.00
    When I remove that repayment and cancel the question
    Then "Marek" still shows 300.00
    When I remove it again and confirm
    Then "Marek" shows 400.00 again

  KAL-DBT-007 @automated
  Scenario: A loan that cannot be saved is told at its field
    Given I am adding a loan
    When I leave the person blank, or write a currency that is not three letters
    Then the field says what is wrong, in my own language, and the dialog stays open
    And a loan in another currency is totalled on its own line, not added to złoty

  KAL-DBT-008 @automated
  Scenario: A link to one loan marks it
    Given a "Needs attention" item about a loan to "Ania"
    When I open its link to the Personal Loans page
    Then the page scrolls to the loan to "Ania" and marks it
```

## Feature: Investment Tracking

Beyond cash: the value of ETFs, stocks, and bonds tracked alongside
accounts for a full net-worth picture.

```gherkin
Feature: Investment Tracking
  As a user
  I want to track investment holdings and their value
  So that my net worth includes more than my bank accounts

  KAL-INV-001 @automated
  Scenario: Add a holding
    Given I am on the Investments page
    When I add 10 units of ETF "V80A" bought at 420.00 each
    Then the holding appears with a cost basis of 4200.00

  KAL-INV-002 @automated
  Scenario: Update the valuation
    Given a holding of 10 units of "V80A"
    When I update the unit price to 450.00
    Then the holding value shows 4500.00 and gain +300.00

  KAL-INV-003 @automated
  Scenario: Investments count toward net worth
    Given accounts total 20000.00 and holdings are valued at 4500.00
    When I view the net worth summary
    Then it shows 24500.00 with an investments breakdown

  KAL-INV-004 @automated
  Scenario: Contribution linked to a transfer
    Given a 1000.00 transfer to my brokerage account
    When I link it to a purchase of "V80A" units
    Then the transfer is categorised as an investment contribution

  KAL-INV-005 @automated
  Scenario: The balance sheet splits into held, owned and owed
    Given accounts holding 6000.00, physical assets worth 2000.00
      And 2000.00 owed on a credit account
    When I view the net worth summary
    Then the balance-sheet bar reads 60% in accounts, 20% physical, 20% owed

  KAL-INV-006 @automated
  Scenario: A transfer that landed on a tracked account cannot pay for a purchase
    Given a 1000.00 transfer from my current account to my brokerage cash account in Kaleta
    When I try to link it to a purchase of "V80A" units
    Then the link is refused, because that money already counts as the brokerage account's cash
      And I am told to link the row that left the brokerage account instead

  KAL-INV-007 @automated
  Scenario: An archived holding leaves net worth
    Given accounts total 20000.00 and a holding of 10 units of "V80A" at 420.00
    When I archive the holding
    Then net worth shows 20000.00
      And the holding is still listed on the Investments page as archived

  KAL-INV-008 @automated
  Scenario: Purchases are added, corrected, unlinked and deleted
    Given a holding of 10 units of "V80A" bought at 420.00
    When I add a purchase of 5 units at 400.00
    Then the cost basis shows 6200.00
    When I unlink a purchase from the payment that paid for it
    Then that payment no longer reads as an investment contribution
    When I delete the added purchase
    Then the holding keeps only its first purchase

  KAL-INV-009 @automated
  Scenario: Deleting a holding keeps the ledger
    Given a holding whose purchase was paid by a 420.00 expense
    When I delete the holding
    Then the holding, its purchases and its prices are gone
      And the 420.00 expense is still in the ledger, no longer marked as a contribution

  KAL-INV-010 @automated
  Scenario: A holding is refused at the field that is wrong
    Given I am on the Investments page
    When I add a holding whose name is only spaces
    Then the name field says "Give the holding a name."
      And no holding is added
    When I add a holding in currency "PL", or 10.123456789 units
    Then the field says that a currency is three letters, or that units have at most 8 decimal places
```

## Feature: Net Worth

The balance sheet on one page: what the accounts hold, what the physical
assets and the investments are worth, and what is owed.

```gherkin
Feature: Net Worth
  As a user
  I want to see everything I own and owe in one place
  So that I know my net worth and its shape

  KAL-NWT-001 @automated
  Scenario: A physical asset is added, edited and deleted
    Given I am on the Net Worth page
    When I add a flat of type "Real Estate" worth 350000.00
    Then it is listed under Physical assets with 350 000.00
    When I change its value to 360000.00 and its name
    Then the list shows the new name with 360 000.00
    When I delete it and confirm
    Then it is no longer listed

  KAL-NWT-002 @automated
  Scenario: A physical asset without a name or below zero is refused at its field
    Given I am adding a physical asset on the Net Worth page
    When I save it with a blank name
    Then the name field says it must not be blank, and the dialog stays open
    When I give it a name and a value of -1.00
    Then the value field says to enter 0 or more, and nothing is added

  KAL-NWT-003 @automated
  Scenario: The balance sheet is exported as CSV
    Given accounts, a physical asset and a holding
    When I export the Net Worth page as CSV
    Then the file lists every account, physical asset and holding with its side
    And the amounts of each side add up to that side's total on the page

  KAL-NWT-004 @automated
  Scenario: Each account is on its side, and a currency without a rate is named
    Given a checking account with 6000.00 and a credit card owing 2000.00
      And an account in CHF with no known rate to PLN
    When I open Net Worth
    Then the checking account is under Assets with 6 000.00
    And the card is under Liabilities with 2 000.00 owed
    And a note says that the CHF account was counted 1:1

  KAL-NWT-005 @automated
  Scenario: The net-worth statement is part of Net Worth
    Given I had bookmarked the Net Worth Statement report
    When I open its old address
    Then I am on the Net Worth page
    And the report library no longer lists the statement

  KAL-DSH-014 @automated
  Scenario: The investments are listed below the chart
    Given 13 investment holdings
    When I open Net Worth
    Then the investments are listed below the chart
    And the hero row holds only the headline and the physical assets
```

## Feature: AI Insights

Natural-language analysis of the ledger — the commercial layer on top
of the open core (see roadmap: paid tier = AI + hosting).

```gherkin
Feature: AI Insights
  As a user
  I want plain-language summaries and anomaly call-outs
  So that the data tells me things I did not think to ask

  KAL-AIN-001 @planned
  Scenario: Monthly narrative summary
    Given a closed month of transactions and budgets
    When I open the month's AI summary
    Then I see a short narrative covering totals, biggest deviations, and trends

  KAL-AIN-002 @planned
  Scenario: Anomaly is pointed out with context
    Given electricity spending doubled versus its 6-month average
    When the monthly summary is generated
    Then the summary highlights the electricity anomaly with the comparison
```

## Feature: Report Builder

The ad-hoc builder: the query reads as a sentence, and every part of the
sentence is the control that changes it.

```gherkin
Feature: Report Builder
  As a user
  I want to read my report query as a sentence before I run it
  So that I can see what I am about to ask without reading a form

  KAL-RPT-001 @automated
  Scenario: The sentence reflects the state and a saved report comes back
    Given I am on the report builder
    Then the sentence reads "Sum of amount", "Category", "expenses", "this year", "10"
    When I change the grouping to "Account"
      And I drag "Count" from the rail onto the measure slot
    Then the sentence reads "Count" grouped by "Account"
    When I run the report
    Then the chart is titled by account
    When I save the report as "Spend by account"
      And I open the builder afresh
      And I open "Spend by account" from the rail
    Then the sentence reads "Account" again
      And the header carries the saved report's name

  KAL-RPT-002 @automated
  Scenario: The bar result reads as rows, each with its value and its share
    Given I am on the report builder
      And the chart type is "Bar"
    When I run the report
    Then each result is a row carrying its name, a bar, its value and its
      share of the total
      And the rows are ranked largest first
      And the card's title line carries the total

  KAL-RPT-003 @automated
  Scenario: The eyebrow names the report and what it is drawn from
    Given I am on the report builder
    Then the line above the title says the report is unsaved
      And it says how many transactions are in the ledger
    When I run the report
    Then it says how many transactions the report took in
    When I save the report as "Spend by account"
    Then the line above the title names the report instead

  KAL-RPT-004 @automated
  Scenario: A total is only shown where the rows add up to something
    Given I am on the report builder
    When I measure by "Sum of amount" and run the report
    Then the card's title line carries the total of the rows
    When I measure by "Average amount" and run the report
    Then the card's title line carries no total,
      because a sum of averages is not the average of anything

  KAL-RPT-005 @automated
  Scenario: A second dimension turns the table into a pivot
    Given I am on the report builder
      And the sentence offers an unused second dimension
    When I add "Month" as the second dimension
      And I set the chart type to "Table"
      And I run the report
    Then the result is a grid with a column per month
      And each row carries its own Total
      And the grid ends in a Total row that adds the columns up

  KAL-RPT-006 @automated
  Scenario: With a second dimension the bars stack instead of ranking
    Given I am on the report builder
      And the chart type is "Bars"
    When I add "Month" as the second dimension
      And I run the report
    Then the result is one stacked bar per row, a segment per month
      And it is no longer the ranked rows a single dimension draws

  KAL-RPT-007 @automated
  Scenario: A saved report without a second dimension loads unchanged
    Given a report saved before the second dimension existed
    When I open it from the rail
    Then the second dimension reads as unused
      And the result is drawn as the ranked rows it always was

  KAL-RPT-008 @automated
  Scenario: A moving average on a monthly report adds the column and the dashed line
    Given I am on the report builder
      And the report is grouped by "Month" over "All Time"
    When I turn on "3-month average" from the sentence's last clause
    Then the sentence ends "with 3-month average"
      And the card's title line ends ", 3-month average"
    When I set the chart type to "Table" and run the report
    Then the table carries an "MA(3)" column after the value
    When I set the chart type to "Line" and run the report
    Then the average is drawn as a second, dashed line in the series' own hue

  KAL-RPT-009 @automated
  Scenario: Change on a pivot runs along each row's months
    Given a category with 9 000 spent in January 2025 and 7 000 in February 2025
      And I am on the report builder over "All Time"
    When I add "Month" as the second dimension
      And I turn on "change"
      And I set the chart type to "Table" and run the report
    Then beside February the category's row reads "-2 000.00" and "-22%"
      And beside March, a month with no spend, it reads "-7 000.00" and "-100%"

  KAL-RPT-010 @automated
  Scenario: Columns that need a time axis are unavailable on a category report
    Given I am on the report builder
      And the report is grouped by "Category" with no second dimension
    When I open the sentence's last clause
    Then "change" and "3-month average" are disabled
      And each says it needs a grouping that runs in time
      And "share" and "rank" can still be turned on

  KAL-RPT-011 @automated
  Scenario: A trend on a monthly report draws every period, not a top N
    Given I am on the report builder
      And the report is grouped by "Month" with no second dimension
    When I turn on "3-month average" from the sentence's last clause
    Then the sentence's limit clause reads "all periods" instead of "10"
      And the limit slot is disabled, because a trend is drawn for every period
    When I turn the trend column back off
    Then the limit clause reads "10" again
      And the limit slot can be opened

  KAL-RPT-012 @automated
  Scenario: A Polish session reads headers and labels in Polish
    Given my language is Polish
    When I run a report grouped by "weekday" measured by "Total Amount"
      And I run a report grouped by "type"
      And I run a report grouped by "category" with an uncategorised bucket
    Then the measure header reads "Suma kwot", not "Total Amount"
      And each weekday row names the day in Polish, not in English
      And an expense row reads "Wydatek", not "expense"
      And the uncategorised bucket reads "Bez kategorii", not "Uncategorised"
      And a folded "Other" row reads "Pozostałe", not "Other"
    Because the API gives each label a kind (a weekday's number, a type, a
    bucket) and the page says it in the member's language.

  KAL-RPT-017 @automated
  Scenario: A query the builder cannot run is refused at its part
    Given I build a report query
    When it has no transaction type
    Then it is refused at the types, with "Choose at least one type."
    When its second dimension is the same as its grouping
    Then it is refused at the second dimension
    When it keeps more than 100 rows, or a custom date that does not exist
    Then it is refused at the number of rows, or at that date
      And a refused report is not saved
    When I change the grouping to the second dimension while I edit
    Then the second dimension is cleared instead

  KAL-RPT-018 @automated
  Scenario: A saved report that is gone says so
    Given I saved the report "Wydatki według konta"
    When I delete it
      And I delete it again, from a tab that still lists it
    Then I am told the report no longer exists
      And the other saved reports are still there
      And nobody of another family can open or delete my reports

  KAL-RPT-019 @automated
  Scenario: A result comes with the query that ran and what that query allows
    Given I run a report with a second dimension and a pie chart
    Then the result names the query that ran, with bars instead of the pie
      And it says which charts and columns the query allows,
        whether the number of rows applies, and whether there is a total
      And each row's label says what it is: a category, a weekday, a type,
        or the uncategorised bucket

  KAL-RPT-020 @automated
  Scenario: A part of the query the report cannot run is refused where it stands
    Given I am on the report builder
    When I untick the only transaction type
    Then the sentence says "Choose at least one type." under it
      And the types are marked, and the query keeps "expenses"
    When I type 150 as the number of rows
    Then the field says "Choose a number from 0 to 100. 0 shows every row."
      And the limit still reads "10"

  KAL-RPT-021 @automated
  Scenario: A result keeps the query that ran
    Given I ran the report and it is titled "Expenses by category, …" and its months
    When I change the grouping to "Account" without running it
    Then the result keeps its title
      And a line says the query has changed since this run
    When I run the report
    Then it is titled "Expenses by account, …" and the line is gone

  KAL-RPT-022 @automated
  Scenario: A saved report another tab deleted says it is gone
    Given the rail lists a saved report
      And another tab deletes it
    When I delete it from the rail
    Then I am told "This report no longer exists."
      And the rail no longer lists it

  KAL-RPT-023 @automated
  Scenario: A report needs a name to be saved
    Given I am on the report builder
    When I save the report with a name of spaces only
    Then the name field says "Enter a report name."
      And the dialog stays open

  KAL-RPT-024 @automated
  Scenario: The result exports to CSV
    Given I am on the report builder and have not run the report
    Then "Export CSV" is off
    When I run the report on an account with 1 250.50 spent on rent
    Then "Export CSV" gives a file with the line "Czynsz,1250.50" under
      the header "Category,Total Amount"
```

## Feature: Ready-made reports

The report library and the reports in it. They share one frame: a title, the
period controls, the figures, a chart and a table, and an export to CSV.

```gherkin
Feature: Ready-made reports
  As a user
  I want reports that are ready to read
  So that I can see my month or year without building a query

  KAL-RPT-013 @automated
  Scenario: The library lists the ready-made reports
    Given I am on Reports
    Then there is a card for each ready-made report, linked to its page
      And there is a way to the report builder
    When I open the "Income Statement" card
    Then the Income Statement report opens

  KAL-RPT-014 @automated
  Scenario: The income statement of a month
    Given in March I earned 5000.00 salary and spent 1800.00 on rent and 420.50 on food
    When I open the Income Statement for March
    Then the total income reads 5,000.00, the total expenses 2,220.50 and the net 2,779.50
      And the income table lists the salary and the expense table the rent and the food
    When I export it to CSV
    Then the file has one line per category with its type and amount
    When I open a month with nothing in it
    Then the page says there is nothing in this period, and offers no export

  KAL-RPT-015 @automated
  Scenario: The cash-flow statement is part of the income statement
    Given I kept a link to the old Cash Flow Statement
    When I open it
    Then the Income Statement opens instead
      And the library has no card for the Cash Flow Statement

  KAL-RPT-016 @automated
  Scenario: A report refuses a range it cannot draw, under the field
    Given I open a report over a range of days, such as Money Flow
    When I pick a range that ends before it starts
    Then the page says "The end of the period is before its start." under the last day
      And no figure or chart of the report is shown
    When I ask for a range of more than 366 days
    Then the report is refused the same way, at the last day
      And a range of one day is drawn

  KAL-RPT-301 @automated
  Scenario: The largest expenses of a window, each one a way to the ledger
    Given 3 days ago I spent 912,345.67 on a roof, 10 days ago 845,000.00 on a car
      And 60 days ago 880,000.00 on a boat
      And 5 days ago I earned 990,000.00 from a sale
      And an expense of 999,999.00 is dated next week
    When I open Largest Transactions with a window of 90 days
    Then the roof comes first at 912,345.67, then the boat, then the car
      And neither the sale nor next week's expense is listed, because the report
      lists expenses that have happened
    When I choose a window of 30 days
    Then the boat is no longer listed
    When I export it to CSV
    Then the file has the roof's line with its date, account, category,
      description and amount
    When I open the roof's row
    Then the ledger opens on its day and account, with the roof in it

  KAL-RPT-302 @automated
  Scenario: Budget against spending for one calendar month
    Given for May I budgeted 1,000.00 for "Dom" and 300.00 for "Kino"
      And in May I spent 1,250.00 on "Dom", 120.00 on "Kino",
      80.00 on "Prezenty", which has no budget, and 40.00 on no category
    When I open Budget vs Actual for May
    Then the total planned reads 1,300.00, the total actual 1,490.00
      and one category is over budget
      And "Dom" reads planned 1,000.00, actual 1,250.00 and variance -250.00
      And "Prezenty" reads planned 0.00 and variance -80.00, without a percentage
      And the spending without a category has a row of its own
      And the page says that it counts the calendar month, and how it differs
      from the Realization tab of Budgets
    When I export it to CSV
    Then the file has one line per category with planned, actual, variance
      and percentage
    And two categories that share a name keep a row and a plan each

  KAL-RPT-201 @automated
  Scenario: The savings rate of each month
    Given 17 months ago I earned 4000.00 and spent 3000.00
    When I open the Savings Rate for the last 24 months
    Then that month's row reads income 4,000.00, expenses 3,000.00, savings 1,000.00 and 25.0%
      And the page says the average counts a month without income as 0%
      And it says the last month is this one, which is not over yet
      And the chart draws the 20% target across the rate
    When I export it to CSV
    Then the file has that month's line with the same figures

  KAL-RPT-202 @automated
  Scenario: A year against the year before
    Given three years ago I spent 1200.00 in March and earned 1500.00 in June
      And the year before it I spent 1000.00 in March and 500.00 in May, and earned 2000.00 in June
    When I open Year-over-Year for that year, on expenses
    Then that year reads 1,200.00, the year before 1,500.00 and the difference -300.00
      And the difference reads as good news: less was spent
    When I export it to CSV
    Then March reads 1200.00 against 1000.00, 200.00 and 20.0%
    When I compare income instead
    Then that year reads 1,500.00, the year before 2,000.00 and the difference -500.00
      And the difference reads as bad news: less was earned
    When I open the year in progress
    Then both years are compared over its months so far, and the page says so

  KAL-RPT-203 @automated
  Scenario: The summary of a year
    Given five years ago I earned 10000.00 and spent 3000.00 on rent and 1500.00 on food
    When I open the Year-to-Date Summary for that year
    Then income reads 10,000.00, expenses 4,500.00, the net 5,500.00 and the savings rate 55.0%
      And the page says it summed the whole year, from 1 January to 31 December
      And a category's share in the ring is of all the year's expenses, not of the ten drawn
    When I export it to CSV
    Then the file has the totals, the savings rate 55.00 and the categories, rent first

  KAL-RPT-101 @automated
  Scenario: Spending by category over a range of days
    Given in October I spent 300.00 on rent on the 31st and 100.00 on a film on the 5th
      And 50.00 on books on the 1st of November
    When I open Spending by Category from the 1st to the 31st of October
    Then the rent reads 300.00 and 75.0%, the film 100.00 and 25.0%
      And the books are not listed
    When I export it to CSV
    Then the file has one line per category with its amount and share

  KAL-RPT-102 @automated
  Scenario: Money flow shows the loan money beside the net
    Given in July I earned 6000.00, spent 2500.00 on rent and lent Ola 400.00
    When I open Money Flow for July
    Then the surplus reads 3,500.00, as income less expenses
      And beside it, lent or repaid reads 400.00
      And the ribbon from the budget to the surplus carries 3,100.00
```

## Feature: Money Flow

How income feeds expenses through the budget — a Sankey of the period.

```gherkin
Feature: Money Flow
  As a user
  I want to see money moving from income categories through the budget into expenses
  So that I understand where my paycheck ends up at a glance

  KAL-FLW-001 @automated
  Scenario: Diagram renders income → budget → expenses for a month
    Given income and expense transactions in the current month
    When I open the Money Flow report for that month
    Then I see a Sankey diagram with income categories feeding a Budget pool
    And expense categories flow out of the Budget pool
    And KPI totals show income, expenses, and the net surplus or deficit

  KAL-FLW-002 @automated
  Scenario: Surplus appears as a savings sink and a deficit as a source
    Given a month whose income exceeds expenses
    When I open the Money Flow report for that month
    Then a Surplus node receives the leftover from Budget
    Given a month whose expenses exceed income
    When I open the Money Flow report for that month
    Then a "Covered from savings" node feeds Budget to balance the graph

  KAL-FLW-003 @automated
  Scenario: Split transactions land in their own category ribbons
    Given a split expense with lines in "Groceries" and "Alcohol"
    When I open the Money Flow report for that period
    Then each split line appears as its own expense ribbon with its own amount

  KAL-FLW-004 @automated
  Scenario: Account view shows internal transfers between accounts
    Given an internal transfer between accounts in the period
    And ordinary income and expense transactions in the same period
    When I open the Money Flow report in Accounts view
    Then income flows into the account and expenses leave it
    And the transfer appears as a ribbon between the two account nodes
    And income and expense totals ignore the transfer amounts

  KAL-FLW-005 @automated
  Scenario: Transfer ribbon follows the stored direction, not row order
    Given two imported rows are paired as a transfer of 300.00 from "Source" to "Destination"
    And the arriving row was recorded before the leaving row
    When I open the Money Flow report in Accounts view
    Then the ribbon runs from "Source" to "Destination"
    And no ribbon runs from "Destination" to "Source"
```

---

# Workflow 7 — Platform

Cross-cutting guarantees: access control, data safety, automation.

## Feature: Localized error messages

```gherkin
Feature: Localized error messages
  As a Polish-speaking user
  I want handled domain errors shown in my own language
  So that an error toast is as readable as the rest of the app

  KAL-ERR-001 @automated
  Scenario: A domain-error toast speaks the session's language
    Given a payee-identity conflict carries the key "errors.payee.identity_taken"
    And the parameters are pattern "lidl poznan" and owner "Lidl sp z o o"
    Then the Polish message reads "„lidl poznan” jest już wariantem nazwy odbiorcy „Lidl sp z o o”"
    And the English message reads "'lidl poznan' is already an identity of payee 'Lidl sp z o o'"
    And every first-cohort error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-002 @automated
  Scenario: A transaction-service error toast speaks the session's language
    Given pairing a row with itself carries the key "errors.transaction.transfer_needs_two_rows"
    Then the Polish message reads "Przelew wymaga dwóch różnych transakcji."
    And the English message reads "A transfer needs two different transactions."
    And a split-sum mismatch of 100.00 with -3.50 remaining reads in Polish "Kwoty pozycji muszą sumować się do 100.00; pozostało -3.50."
    And every transaction error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-003 @automated
  Scenario: An irregular-fund error toast speaks the session's language
    Given recording a payment without a category carries the key "errors.irregular_item.payment_needs_category"
    Then the Polish message reads "Wybierz kategorię płatności."
    And the English message reads "Choose a category for the payment."
    And a missing fund 404 for fund 123 reads in Polish "Nie znaleziono funduszu 123."
    And every irregular-item error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-004 @automated
  Scenario: A funds/salary/debt service error toast speaks the session's language
    Given pairing a savings-goal contribution against a missing fund carries the key "errors.reserve_fund.fund_not_found"
    And the parameter is fund_id 999999
    Then the Polish message reads "Nie znaleziono funduszu rezerwowego 999999."
    And the English message reads "Reserve fund 999999 not found."
    And a reserve-fund, gift, salary and personal-loan error each resolves its own key
    And every funds-cohort error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-005 @automated
  Scenario: A core-CRUD service error toast speaks the session's language
    Given selecting no year for the annual plan carries the key "errors.budget.year_required"
    Then the Polish message reads "Należy wybrać co najmniej jeden rok"
    And the English message reads "At least one year must be selected"
    And a missing categorisation rule 7 reads in Polish "Nie znaleziono reguły kategoryzacji 7."
    And a rule, subscription, category, budget and account error each resolves its own key
    And every core-cohort error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-006 @automated
  Scenario: A household-sharing error toast speaks the session's language
    Given inviting with a blank e-mail carries the key "errors.household.invite_email_required"
    Then the Polish message reads "Podaj adres e-mail."
    And the English message reads "Enter an e-mail address."
    And a full household of 10 reads in Polish "Gospodarstwo może mieć najwyżej 10 członków, wliczając zaproszenia."
    And every household error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-007 @automated
  Scenario: A two-factor and API-token error toast speaks the session's language
    Given reissuing recovery codes with the factor off carries the key "errors.mfa.enable_before_recovery_codes"
    Then the Polish message reads "Włącz uwierzytelnianie dwuskładnikowe, zanim poprosisz o kody zapasowe."
    And the English message reads "Enable two-factor authentication before asking for recovery codes."
    And changing API tokens without a fresh code carries the key "errors.api_token.confirm_code_before_changing" reading in Polish "Potwierdź kodem uwierzytelniania dwuskładnikowego, zanim zmienisz tokeny API."
    And every 2FA-cohort error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-008 @automated
  Scenario: An encryption and local-identity error toast speaks the session's language
    Given demoting the last administrator carries the key "errors.local_identity.last_admin_cannot_demote"
    Then the Polish message reads "Ostatni administrator nie może przestać nim być."
    And the English message reads "The last administrator cannot stop being one."
    And unlocking during a re-key carries the key "errors.key.rekeying" reading in Polish "Twoje gospodarstwo jest w trakcie zmiany kluczy. Spróbuj ponownie za chwilę."
    And a key-less raise from these services still renders its English message unchanged
    And every encryption-cohort error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-009 @automated
  Scenario: An admin and infrastructure error toast speaks the session's language
    Given an NBP rate fetch over empty JSON carries the key "errors.nbp_rate.empty_response"
    Then the Polish message reads "Odpowiedź NBP (tabela A) była pusta lub nieoczekiwana."
    And the English message reads "NBP Table A response was empty or unexpected."
    And a blank bug-report summary carries the key "errors.bug_report.field_required" reading in English "Summary is required"
    And a too-long family name of 100 reads in Polish "Nazwa rodziny może mieć najwyżej 100 znaków."
    And a backup-restore refusal keeps its English message and carries the key "errors.data.backup_missing_metadata"
    And every admin and infrastructure error key interpolates its parameters without a missing-placeholder error

  KAL-ERR-010 @automated
  Scenario: A long-tail service error toast speaks the session's language
    Given promoting an unplanned charge without a name carries the key "errors.unplanned_radar.name_required"
    Then the Polish message reads "Transakcja planowana wymaga nazwy."
    And the English message reads "A planned transaction needs a name"
    And a missing import rule 7 reads in Polish "Nie znaleziono reguły importu 7."
    And an import-rule, annual-review, unplanned-radar, planned-transaction, planned-price-drift and account-deletion error each resolves its own key
    And a report grouped by the same dimension twice keeps its English message, as the Reports builder renders it inline
    And every long-tail error key interpolates its parameters without a missing-placeholder error
```

## Feature: Authentication

```gherkin
Feature: Single-user authentication
  As the Kaleta owner
  I want to sign in with a password
  So that only I can access my financial data

  KAL-AUTH-001 @automated
  Scenario: Successful login redirects to the dashboard
    Given a Kaleta user exists with username "e2e" and a known password
    And I am on the login page
    When I enter the correct username and password and submit
    Then I am redirected away from the login page
    And I can see the dashboard

  KAL-AUTH-002 @automated
  Scenario: Wrong password shows a generic error
    Given a Kaleta user exists with username "e2e" and a known password
    And I am on the login page
    When I enter the correct username and a wrong password and submit
    Then I remain on the login page
    And I see a generic invalid-credentials message

  KAL-AUTH-003 @automated
  Scenario: Unauthenticated deep link redirects to login
    Given I am not signed in
    When I open "/transactions" directly
    Then I am redirected to the login page
    And the redirect preserves the originally requested path

  KAL-AUTH-004 @removed
    # Removed by ADR-38 (postgres-only B2b): there is no setup page; every instance starts at the registry.
  Scenario: Unauthenticated setup page on a configured install redirects to login
    Given a database is already configured
    And I am not signed in
    When I open "/setup" directly
    Then I am redirected to the login page
    And the redirect preserves the originally requested path

  KAL-AUTH-005 @automated
  Scenario: API returns 401 JSON without a bearer token
    Given I am not signed in
    When I request "/api/v1/accounts/" without credentials
    Then the response status is 401
    And the JSON body reports unauthorized

  KAL-AUTH-006 @automated
  Scenario: API returns 200 with a valid bearer token
    Given a valid API bearer token exists
    When I request "/api/v1/accounts/" with the bearer token
    Then the response status is 200

  KAL-AUTH-007 @removed
    # Removed by ADR-38 (postgres-only B2b): logins live in the registry; `kaleta-admin reset-password` (KAL-TEN-019) resets them.
  Scenario: CLI resets the single-user password interactively
    Given a configured database with one user "alice" whose password is "old-password-1"
    When I run `uv run kaleta --reset-password` and enter "new-password-9" twice
    Then the command exits successfully
    And "alice" can authenticate with "new-password-9"
    And "alice" cannot authenticate with "old-password-1"

  KAL-AUTH-008 @automated
  Scenario: Login locks after five failed attempts from the same IP
    Given a Kaleta user exists
    And I am on the login page
    When I submit five wrong passwords from the same client
    Then further login attempts are rejected with a rate-limit message
    And the lock lasts 15 minutes

  KAL-AUTH-042 @automated
  Scenario: Repeated wrong passwords for one e-mail lock that e-mail regardless of source address
    Given a Kaleta user exists
    When five wrong passwords are submitted for one e-mail, each from a different client address
    Then that e-mail is locked out even though no single address reached five failures
    And the lock lasts 15 minutes

  KAL-AUTH-043 @automated
  Scenario: A password manager can tell the sign-in fields apart
    When I open the login page
    Then the e-mail and the password sit in one form
    And the e-mail field is marked as the username and opens the e-mail keyboard
    And the password field is marked as the current password
    And where I choose a new password, the fields are marked as new and the form names my account
    And the second-factor code is marked as a one-time code, and the recovery code is never suggested

  KAL-AUTH-044 @automated
  Scenario: Enter submits the login once, and a failure is announced
    Given I am on the login page
    When I type a wrong password and press Enter, four times
    Then each time an alert says "Invalid e-mail or password."
    And I am still in the password field
    And I am not locked out, because four failures were counted and not eight

  KAL-AUTH-009 @automated
  Scenario: Sessions expire after the configured TTL
    Given KALETA_SESSION_TTL_HOURS is 72
    And I signed in more than 72 hours ago
    When I open a protected page
    Then I am redirected to the login page

  KAL-AUTH-010 @automated
  Scenario: A cookie write without the CSRF proof is refused
    Given I am authenticated via the UI session cookie
    When I GET "/api/v1/accounts/"
    Then the response status is 200
    When I POST "/api/v1/accounts/" with a valid body using only the session cookie
    Then the response status is 403
    And the error code is "csrf_failed"
    And no account was created
    When I POST "/api/v1/accounts/" with a bearer token
    Then the response status is 201

  KAL-AUTH-011 @automated
  Scenario: A failed login does not move the submit button
    Given I am on the login page
    When I submit a wrong password
    Then the message "Invalid username or password." is shown
      And the Log in button is exactly where it was before I clicked it

  KAL-AUTH-012 @removed
    # Removed by ADR-38 (postgres-only B2b): the login page is the same for every instance and shows no counts.
  Scenario: The login panel counts, and says nothing more
    Given there are transactions in the ledger
    When I open the login page without logging in
    Then the panel shows how many transactions, accounts and months there are
      And it shows no amount, no account name and no payee
```

## Feature: Two-factor authentication

```gherkin
Feature: Two-factor authentication
  As the Kaleta owner
  I want a second factor on top of my password
  So that a stolen password alone does not open my whole ledger

  KAL-AUTH-013 @automated
  Scenario: Enrolling a second factor from Settings
    Given I am signed in
    And two-factor authentication is off
    When I open Settings → Security and start the two-factor setup
    Then I see a QR code and the key spelled out for apps that cannot scan
    When I enter the code the authenticator app shows
    Then two-factor authentication is on
    And I am shown ten one-time recovery codes

  KAL-AUTH-014 @automated
  Scenario: Signing in asks for the code after the password
    Given two-factor authentication is on
    And I am on the login page
    When I enter the correct username and password and submit
    Then I am sent to the code prompt
    When I enter a wrong code
    Then I stay on the code prompt and see that the code is not right
    When I enter the code the authenticator app shows
    Then I am signed in

  KAL-AUTH-015 @automated
  Scenario: A recovery code signs me in once
    Given two-factor authentication is on
    And I have my recovery codes
    And I have given the correct password on the login page
    When I choose to use a recovery code and enter one
    Then I am signed in
    And one fewer recovery code is left
    When I sign in again and enter the same recovery code
    Then it is refused

  KAL-AUTH-016 @automated
  Scenario: A session waiting on the code reaches nothing
    Given two-factor authentication is on
    And I have given the correct password but not the code
    When I request "/transactions"
    Then I am redirected to the login page
    When I request "/api/v1/accounts/" with that session cookie
    Then the response status is 401

  KAL-AUTH-017 @automated
  Scenario: Creating an API token asks for the code again
    Given two-factor authentication is on
    And I have not entered a code in the last 10 minutes
    When I try to create an API bearer token
    Then it is refused until a current code is given
    And revoking a token is refused on the same terms
    And a recovery code is accepted in place of the current code
    But with two-factor authentication off neither is asked for

  KAL-AUTH-018 @removed
    # Removed by ADR-38 (postgres-only B2b): `kaleta-admin reset-password --disable-mfa` (KAL-TEN-021) does this now.
  Scenario: The CLI can drop the second factor for a locked-out self-hoster
    Given a configured database whose user has two-factor authentication on
    When I run `uv run kaleta --reset-password --disable-mfa`
    Then the command exits successfully
    And two-factor authentication is off
    And the new password signs the user in
    When I run `uv run kaleta --reset-password` without the flag
    Then two-factor authentication stays on

  KAL-AUTH-019 @automated
  Scenario: Reissuing recovery codes replaces the whole set
    Given two-factor authentication is on
    And I am signed in
    When I ask Settings → Security for my recovery codes
    Then I am shown ten codes, none of them one I was given before
    And the card says ten are left

  KAL-AUTH-020 @automated
  Scenario: Turning two-factor authentication off needs both the password and a code
    Given two-factor authentication is on
    And I am on Settings → Security
    When I give the right password and the right code
    Then two-factor authentication is off
    And signing in needs only the password again
    When it is on again and I give a wrong password with a right code
    Then I am told the password or code is not right
    And giving a right password with a wrong code says exactly the same thing
    And after five wrong answers I am told to wait rather than tried again

  # Implemented; @planned until someone walks it by hand (ten minutes of
  # wall clock is not something the e2e harness can stage).
  KAL-AUTH-021 @planned
  Scenario: A code prompt left open too long sends me back to the password
    Given I have given the right password and am at the code prompt
    When I leave it open for longer than ten minutes and then give a code
    Then I am returned to the sign-in page
    And I am told it took too long and to sign in again

  KAL-AUTH-022 @automated
  Scenario: A code prompt whose factor was turned off sends me back
    Given I have given the right password and am at the code prompt
    When two-factor authentication is turned off in another tab
    And I give a code at the prompt
    Then I am returned to the sign-in page
    And I am told my password is now all I need

  # Implemented; @planned until someone walks it by hand (it needs
  # KALETA_SECRET_KEY rotated between two requests).
  KAL-AUTH-023 @planned
  Scenario: A secret written under a different key says so
    Given two-factor authentication is on
    And KALETA_SECRET_KEY has been changed since I enrolled
    When I give the right password and then any code
    Then I am told the second factor cannot be read on this install
    And I am told to ask for `kaleta-admin reset-password --disable-mfa` and set it up again

  # Implemented (views/login_mfa.py checks is_enabled() before submitting, so
  # this answer never reaches mfa_rate_limiter.record_failure). @planned
  # because the limiter lives in the app process and the browser cannot read
  # it: proving this needs instrumentation the e2e harness does not have.
  KAL-AUTH-024 @planned
  Scenario: That prompt does not cost me one of my five tries
    Given two-factor authentication was turned off while I sat at the code prompt
    When I give a code and am sent back to the sign-in page
    Then the wrong-code count against me is unchanged

  KAL-AUTH-025 @automated
  Scenario: Behind TLS the session cookie is locked down and lives as long as the session
    Given Kaleta runs with KALETA_SESSION_COOKIE_SECURE=true
    And KALETA_SESSION_TTL_HOURS is 72
    When I open the sign-in page
    Then the response sets the cookie "kaleta_session"
    And the cookie is marked Secure and HttpOnly
    And the cookie carries SameSite=Lax
    And the cookie's Max-Age is 259200 seconds
    And with KALETA_DEBUG=true the startup log warns that login needs TLS

  KAL-AUTH-026 @automated
  Scenario: Signing in hands the browser a new session id
    Given I opened the sign-in page and noted the storage id in my "kaleta_session" cookie
    When I sign in with the right password (and, when it is on, the right code)
    Then the storage id in my cookie is a different one
    And a request carrying the id I had before signing in is sent to the login page

  KAL-AUTH-027 @automated
  Scenario: Signing out hands the browser yet another id and keeps my preferences
    Given I am signed in with dark mode on
    When I sign out
    Then I land on the login page
    And the storage id in my cookie differs from the one I was signed in under
    And a request carrying the signed-in id is sent to the login page
    And when I sign in again dark mode is still on

  KAL-AUTH-028 @automated
  Scenario: Resetting the password from the shell signs every browser out
    Given I am signed in in a browser
    When the operator runs "kaleta-admin reset-password <my e-mail>"
    Then the command says "All browser sessions have been signed out; API bearer tokens are unchanged."
    And on its next page load that browser is sent to the login page with "reason=signed_out_everywhere"
    And a browser that signs in after the reset is let in

  KAL-AUTH-029 @automated
  Scenario: "Sign out everywhere" ends every session, this one included
    Given I am signed in in two browsers
    When in one of them I open Settings → Security and confirm "Sign out everywhere"
    Then that browser lands on the login page
    And the other browser's next page load is sent to the login page with "reason=signed_out_everywhere"
    And the sign-in page says "You were signed out of every browser. Sign in again."

  KAL-AUTH-030 @automated
  Scenario: A revoked session cookie no longer opens the API
    Given I am signed in in a browser whose cookie can read "/api/v1/accounts/"
    When my sessions are revoked from another browser
    Then a GET to "/api/v1/accounts/" with that cookie gets 401

  KAL-AUTH-035 @automated
  Scenario: Changing the second factor signs every other browser out
    Given I am signed in
    When I turn two-factor authentication on, reissue my recovery codes, or turn it off
    Then every session signed in before the change is revoked
    But the browser I made the change in stays signed in
    And a wrong code or password changes nothing

  KAL-AUTH-031 @automated
  Scenario: A session left idle longer than the idle window is signed out
    Given KALETA_SESSION_IDLE_HOURS is 12
    And KALETA_SESSION_TTL_HOURS is 72
    And I signed in 13 hours ago and have made no request since
    When I open a protected page
    Then I am redirected to the login page with "reason=idle" next to "redirect_to"
    And the sign-in page says "You were signed out after a period of inactivity. Sign in again."

  KAL-AUTH-032 @automated
  Scenario: Activity inside the idle window keeps the session alive up to the absolute TTL
    Given KALETA_SESSION_IDLE_HOURS is 12
    And KALETA_SESSION_TTL_HOURS is 72
    And I signed in 30 hours ago
    And my last request was 11 hours ago
    When I open a protected page
    Then the session is still valid
    But once I signed in 73 hours ago, recent activity no longer keeps it valid

  KAL-AUTH-033 @automated
  Scenario: With Redis configured, a login survives an app restart
    Given Kaleta runs with KALETA_REDIS_URL pointing at a Redis server
    And I am signed in
    When the app is stopped and started again
    Then my next page load is still signed in
    And no session file was written under "~/.kaleta/nicegui"
    But without KALETA_REDIS_URL the login survives the restart in session files that only the owner can read

  KAL-AUTH-034 @automated
  Scenario: Five failed logins on one replica lock the account on the other
    Given two replicas of Kaleta share one Redis through KALETA_REDIS_URL
    When five logins from one address fail on the first replica
    Then a login from that address on the second replica is refused for 15 minutes
    And failures split between the replicas add up to the same lock

  # @manual for the visible toast: the limiter fails closed by raising a Redis
  # error (the integration test pins that the view layer catches exactly that
  # error — KAL-AUTH-041). Driving it to the toast in a browser is not
  # reproducible in the e2e harness, because the only trigger (KALETA_REDIS_URL
  # set and Redis unreachable) also backs NiceGUI's session storage, so the
  # login page 500s before the submit handler runs.
  KAL-AUTH-041 @manual
  Scenario: A login attempt says so when the rate limiter's backend is down
    Given Kaleta runs with KALETA_REDIS_URL pointing at a Redis that is unreachable
    And I am on the login page
    When I submit my e-mail and password
    Then I am not signed in
    And I see a message that the sign-in service is temporarily unavailable
    And the same is true of the second-factor prompt and the Security settings dialogs

  # Hosted (KALETA_AUTH_BACKEND=supabase): Supabase Auth holds the factor and
  # checks the codes; Kaleta keeps the recovery codes.

  KAL-AUTH-036 @automated
  Scenario: On the hosted instance the second factor is set up with the provider
    Given I am signed in to a hosted account
    And two-factor authentication is off
    When I start the two-factor setup in Settings → Security
    Then I am asked for my password before anything else
    And with the right one I see a QR code from the sign-in service
    When I enter the code the authenticator app shows
    Then the sign-in service holds a verified factor for me
    And I am shown ten one-time recovery codes that Kaleta keeps
    But a wrong password, a wrong code or a cancel leaves no factor behind

  KAL-AUTH-037 @automated
  Scenario: A hosted sign-in reaches aal2 before it opens anything
    Given two-factor authentication is on for my hosted account
    When I give the right password, or follow a magic sign-in link
    Then I am sent to the code prompt and nothing else is open to me
    And the provider's half-finished session is held in memory, never in the session store
    When I enter a wrong code
    Then I stay on the code prompt and see that the code is not right
    When I enter the code the authenticator app shows
    Then the sign-in service confirms the session at aal2
    And I am signed in

  KAL-AUTH-038 @automated
  Scenario: A hosted recovery code removes the factor and asks for a new one
    Given two-factor authentication is on for my hosted account
    And I have given the right password
    When I choose to use a recovery code
    Then I am told it works once and turns two-factor authentication off
    When I enter one of my recovery codes
    Then I am signed in
    And the sign-in service no longer holds my factor
    And I land on Settings → Security, which asks me to set it up again
    And every sign-in until I do lands there too
    But a code that is not one of mine removes nothing

  KAL-AUTH-039 @automated
  Scenario: Hosted step-up and turning it off ask the provider
    Given two-factor authentication is on for my hosted account
    When an action asks me to confirm it is me
    Then I give my password and a current code, and the sign-in service checks both
    And a recovery code is not taken there
    When I turn two-factor authentication off with the right password and code
    Then the sign-in service no longer holds my factor
    And a wrong password and a wrong code are answered with the same sentence

  # Implemented; @planned until someone walks it on the hosted instance (it
  # needs a real Supabase project and an authenticator app).
  KAL-AUTH-040 @planned
  Scenario: The hosted second factor, end to end
    Given a hosted account on the deployed instance
    When I enrol, sign out and sign in again with the code
    Then the session the sign-in service issued reports aal2
    When I sign out and sign in with a recovery code instead
    Then I am sent to set two-factor authentication up again

  KAL-AUTH-045 @automated
  Scenario: A secret prompt locks after too many wrong tries, for this member only
    Given two-factor authentication is on for me and for a member of another family
    And that member has the same user id in their family as I have in mine
    When I give a wrong code to the step-up prompt five times
    Then the fifth answer is 429 "too_many_attempts" with the seconds left
    And a right code is refused in the same way until the lock ends
    But the other family's member proves their code at once
    When the store that counts wrong tries cannot be reached
    Then a right code is refused with 503 "attempts_unavailable"
    And the prompt stays shut: nothing was proved

  KAL-AUTH-046 @automated
  Scenario: Proving the second factor again over the API
    Given two-factor authentication is on
    And I am signed in in the browser
    When I send a current code to POST /api/v1/session/step-up
    Then the answer is 204
    And GET /api/v1/auth/mfa says no step-up is due for ten minutes
    And an action that needs a fresh step-up goes ahead, and is refused
      with 403 "step_up_required" once the proof is older than ten minutes
    And a wrong code is refused at its field, and a spent recovery code too
    When two-factor authentication was turned off meanwhile
    Then the prompt answers 409 "mfa_off" and counts no try
    And a bearer token, a request without a session or without the CSRF token
      cannot step up

  KAL-AUTH-047 @automated
  Scenario: Changing the second factor needs a fresh proof, from the browser only
    Given two-factor authentication is on
    And I am signed in in the browser
    When I ask for new recovery codes more than ten minutes after my last code
    Then I am refused with 403 "step_up_required" until I step up again
    When I turn two-factor authentication off
    Then the password and a current or recovery code in that same request are the proof
      and no separate step-up is asked for
    And without both of them right it is refused, with one sentence for either half
    And my browser's step-up stamp goes with the factor
    And a bearer token, a request without a session or without the CSRF token
      cannot set up, confirm, abandon, reissue or turn off a factor
  KAL-AUTH-048 @automated
  Scenario: A bearer token cannot change a passphrase, a factor, a token, a member or the account
    Given I have an API token, and my browser is signed in and unlocked
    When a script sends that token to a route of Settings → Security, such as
      changing the data passphrase, a new recovery code, locking, signing out
      everywhere, or listing, creating and revoking API tokens
    Then each answers 401 and nothing changes
    And the same routes answer 401 without a session
    And a write from my browser without the CSRF token answers 403 "csrf_failed"

  KAL-AUTH-049 @automated
  Scenario: API tokens in Settings → Security
    Given I am signed in and unlocked
    When I create an API token labelled "Home Assistant on the shelf"
    Then the token is shown once, and the list shows its label, "Active" and "Never" used
    And a script can use it as a bearer token
    When I revoke it
    Then the list shows "Revoked" and the script is refused with 401
    And a blank label, one over 100 characters or one with control characters is refused
    And another member's token, or another family's, is neither listed nor revocable
```

## Feature: Hosted accounts (multi-tenant)

The hosted layout of [ADR-35](adr/035-hosted-multi-tenancy-and-user-held-encryption.md):
`KALETA_AUTH_BACKEND=supabase`. Each account (household) lives in a
PostgreSQL schema of its own, named `t_` plus twelve random hex characters; a
`public` registry maps identities to accounts. Since
[ADR-38](adr/038-postgresql-only-one-tenancy-layout.md) every instance has this layout; a
self-hosted one keeps its logins in the registry (`KALETA_AUTH_BACKEND=local`).

```gherkin
Feature: Hosted accounts (multi-tenant)
  As the operator of a hosted Kaleta
  I want every account to live in its own schema, chosen per request
  So that no request can ever read another household's data

  KAL-TEN-001 @automated
  Scenario: Signing up and confirming the e-mail provisions an account at first login
    Given a hosted Kaleta whose identity provider is Supabase Auth
    When I sign up with my e-mail address and a password
    Then I am asked to check my inbox
    And no account schema exists yet
    And signing in before confirming the address is refused with a request to confirm it
    When I follow the confirmation link and sign in
    Then a new schema named "t_" plus 12 hex characters exists for my account
    And the schema name says nothing about my e-mail
    When I choose my data passphrase and acknowledge the recovery code
    Then the dashboard loads
    And signing in again, and unlocking, reuses the same schema

  KAL-TEN-002 @automated
  Scenario: Two accounts with the same data each see only their own
    Given two hosted accounts that each create an account named "Main Checking"
    When each lists its data through every endpoint of the public API
    Then each sees only its own rows, even where the row ids are the same
    And each account's data export holds only that account's rows

  KAL-TEN-003 @automated
  Scenario: A request that does not know its account fails closed
    Given a hosted Kaleta with data in one account
    When a request reaches a data endpoint without its account having been resolved
    Then it fails with a server error
    And it shows no data from any account
    And a request with no credentials at all is refused as unauthorized

  KAL-TEN-004 @automated
  Scenario: An API token works only for the account that issued it
    Given two hosted accounts, each with its own API token
    When the secret of the first account's token is presented under the second account's prefix
    Or under the prefix of an account that does not exist
    Or with no account prefix at all
    Then the request is refused as unauthorized
    And each token keeps working on its own account

  KAL-TEN-005 @automated
  Scenario: A forgotten password is reset through an e-mailed link
    Given a confirmed hosted account
    When I choose "Forgot password?" on the login page and enter my e-mail address
    Then I am told a reset link is on its way, whether or not the address has an account
    When I follow the link and choose a new password
    Then I am sent to the login page with a note that the password changed
    And the old password no longer signs me in
    And the new one signs me in to the same account

  KAL-TEN-006 @automated
  Scenario: A lost confirmation e-mail is sent again
    Given I signed up on a hosted instance and never got the confirmation e-mail
    When I choose "Resend confirmation e-mail" on the "Check your inbox" page
    Then I am told a new link is on its way, whether or not the address can be used
    And the earlier link no longer confirms the address
    When I sign in with the right password before confirming
    Then the login page tells me to confirm first and offers "Resend confirmation e-mail"
    And asking again within a minute sends nothing more, with the same answer
    When I follow the new link
    Then the address is confirmed and I can sign in

  KAL-TEN-007 @automated
  Scenario: A magic link signs in to an existing account
    Given a confirmed hosted account
    When I enter my e-mail address on the login page and choose "E-mail me a sign-in link"
    Then I am told a sign-in link is on its way, whether or not the address has an account
    When I follow the link
    Then I am signed in to the same account, with nothing new provisioned
    When I follow the same link again
    Then I am sent to the login page, told the link is invalid or has expired
    And an address with no account gets no e-mail and no account

  KAL-TEN-008 @automated
  Scenario: The operator lists, suspends and deletes an account from the command line
    Given a hosted Kaleta with one account owned by "ania@example.com"
    When the operator runs "kaleta-admin list"
    Then the account is listed with its schema, status "active" and 1 member
    When the operator runs "kaleta-admin members" for it
    Then "ania@example.com" is listed as its owner
    When the operator suspends it
    Then its status is "suspended" and its members cannot sign in
    When the operator deletes it without "--yes"
    Then nothing is deleted
    When the operator deletes it with "--yes"
    Then every member's identity is removed at the provider
    And the account's schema and registry rows are gone
    And one JSON audit line naming the account is printed
    And when the provider cannot remove an identity, nothing is dropped

  KAL-TEN-009 @automated
  Scenario: The owner deletes the account from Settings
    Given I am signed in as the owner of an account, on any instance, hosted or self-hosted
    When I open Settings, Household and choose "Delete my account" in its Danger zone
    Then I see every member who will lose access
    When I confirm, type my data passphrase and confirm a second time
    And, with two-factor on, give a fresh second-factor code when asked
    Then the account's data and every member's identity are deleted
    And I am signed out
    And signing in with my old password is refused
    But on a self-hosted instance an administrator's login is kept, and their next sign-in starts a new, empty account
    And without a fresh code the deletion is refused while two-factor is on
    And with encryption off there is no passphrase to prove it with, so the button is not offered
    And a wrong passphrase deletes nothing, and too many wrong ones lock the prompt for a while
    And a member who is not the owner is not offered the button, and is refused by the API
    And only a browser session may delete: a bearer token is refused

  KAL-TEN-010 @automated
  Scenario: An account whose migration fails at startup is suspended, the rest start
    Given a hosted Kaleta with two accounts, both behind the installed schema version
    When the instance starts and the first account's migration fails
    Then the first account is suspended and the second is migrated
    And the administrative health probe lists the first account's id as suspended (admin tier only, KAL-SEC-001)
    And the first account's members are refused at sign-in, the second's are let in

  KAL-TEN-011 @removed
    # Removed by ADR-38 (postgres-only C1): the fake backend is gone; local logins need no e-mail provider either (KAL-TEN-024).
  Scenario: The hosted flow runs on a laptop with the debug sign-in backend
    Given KALETA_AUTH_BACKEND=fake
    Then the instance refuses to start unless KALETA_DEBUG=true
    When I sign up with an e-mail address and a password
    Then the address counts as confirmed and my account is provisioned at once
    And the identity is still known after a restart, under the same account
    And deleting the identity means the password no longer signs in

  KAL-TEN-012 @automated
  Scenario: The unlock page says why it asks for the passphrase again
    Given a hosted account whose data passphrase is set
    When I sign in again
    Then the unlock page asks for my data passphrase
    And it says the unlocked key is kept in memory only, so a new sign-in or a server restart asks again

  KAL-TEN-013 @manual
  Scenario: A restarted hosted instance keeps the session and locks the data
    Given a hosted instance with KALETA_REDIS_URL set, or its NiceGUI storage on a persistent volume
    And I am signed in and unlocked
    When the operator restarts the container
    Then my next page load keeps me signed in
    And I am sent to /unlock and asked for my data passphrase
    And the administrative health probe reports keyring_sessions 0 until someone unlocks (admin tier only, KAL-SEC-001)

  KAL-TEN-014 @automated
  Scenario: The hosted demo is an account of its own, reset in place
    Given a hosted Kaleta with KALETA_DEMO=true
    When the nightly job runs "reset_demo.py --tenant demo" for the first time
    Then the demo owner signs in at the provider and their account is provisioned
    And the published demo data passphrase is set up and the account is seeded
    When the job runs again
    Then the same account is reseeded, with no second account provisioned

  KAL-TEN-015 @automated
  Scenario: The first sign-up of an empty self-hosted instance creates its administrator
    Given a Kaleta on the registry layout with local logins and no login yet
    When I open the login page
    Then I am sent to the page that sets up the administrator account
    When I sign up with an e-mail address and a password
    Then my login is the instance administrator
    And my first sign-in provisions the first family, which I own
    And two first sign-ups at once make exactly one administrator
    And the last administrator cannot be disabled or deleted

  KAL-TEN-016 @automated
  Scenario: Sign-up on a self-hosted instance follows its registration mode
    Given a Kaleta on the registry layout with local logins and an administrator
    When the registration mode is "closed"
    Then the sign-up page is not offered and a sign-up is refused
    When the registration mode is "open"
    Then anyone can sign up, and their first sign-in provisions a family of their own

  KAL-TEN-017 @automated
  Scenario: A local login signs in by e-mail, refuses a wrong or disabled one
    Given a local login on the registry layout
    When I sign in with its e-mail in any letter case and the right password
    Then I am signed in to my family
    When the password is wrong, or the administrator disabled the login
    Then the sign-in is refused with the same sentence
    And disabling a login also ends its open sessions and revokes its API tokens
    And deleting a family keeps its owner's login when it is the administrator's

  KAL-TEN-018 @automated
  Scenario: A local login's second factor is checked inside its family
    Given a local login on the registry layout whose member turned two-factor authentication on
    When I sign in with the right password
    Then I am asked for the code from my authenticator
    And a wrong code is refused, the right one signs me in, and the same code twice is refused
    And a recovery code signs me in and is crossed off

  KAL-TEN-019 @automated
  Scenario: The administrator manages local logins from the command line
    Given a Kaleta on the registry layout with local logins
    When the operator runs "kaleta-admin create-login <e-mail> --admin"
    Then the login exists and its password is printed once
    And creating the same address again is refused
    When the operator runs "kaleta-admin reset-password <e-mail>"
    Then a new password is printed once and the old one no longer signs in
    And "kaleta-admin registration open" opens sign-up, "registration" alone shows the mode
    And the login commands refuse to run when the instance does not use local logins

  KAL-TEN-020 @automated
  Scenario: The data passphrase may not be a local login's password
    Given a local login on the registry layout, signed in for the first time
    When I choose my login password as the data passphrase
    Then it is refused: "Choose a passphrase that is not your login password."
    And a member signing in through Supabase is not asked about it

  KAL-TEN-021 @automated
  Scenario: The administrator turns off a member's lost second factor
    Given a local login whose member turned two-factor authentication on and lost the authenticator
    When the operator runs "kaleta-admin reset-password <e-mail> --disable-mfa"
    Then a new password is printed once, the second factor is gone and its sessions end
    And the next sign-in asks only for the new password
    And running it again reports that there is no second factor to remove

  KAL-TEN-022 @automated
  Scenario: KALETA_API_TOKEN acts as the instance administrator in their family
    Given a Kaleta on the registry layout with local logins and KALETA_API_TOKEN set
    When a script calls the API with that token before the administrator exists or has signed in
    Then it is refused with 401
    When the administrator has signed in once
    Then the token reads and writes the administrator's family
    And a different token is refused, and so is the token once the administrator's membership is closed
    And once that login is disabled the token belongs to the next enabled administrator

  KAL-TEN-023 @automated
  Scenario: Every instance has one layout, and the old switches say where they went
    Given an instance configured without KALETA_TENANCY
    Then it keeps a registry and one schema per family
    And its data is encrypted unless KALETA_ENCRYPTION=off, which needs KALETA_DEBUG=true
    When KALETA_TENANCY is still set
    Then the start-up log says it is no longer read
    When I run "kaleta --reset-password" or "kaleta --disable-mfa"
    Then it exits with status 2 and names "kaleta-admin reset-password <e-mail> [--disable-mfa]"

  KAL-TEN-024 @automated
  Scenario: The debug sign-in backend is refused, naming local logins
    Given KALETA_AUTH_BACKEND=fake, with or without KALETA_DEBUG=true
    When Kaleta reads its settings
    Then it refuses to start with "KALETA_AUTH_BACKEND=fake is gone (ADR-38): use local"

  KAL-TEN-025 @automated
  Scenario: The desktop window is refused, naming the browser app
    Given KALETA_MODE=app
    When Kaleta reads its settings
    Then it refuses to start with "KALETA_MODE=app (the desktop window) is gone (ADR-38): run web"
    And KALETA_MODE=web and KALETA_MODE=api still start

  KAL-TEN-026 @automated
  Scenario: Several replicas starting together migrate the database once
    Given a hosted Kaleta started as more than one replica against one database
    When the replicas come up at the same time and each would migrate to head
    Then a database advisory lock lets only one replica run the migration at a time
    And the others wait for the lock rather than migrating concurrently
    And a migration run that fails releases the lock for the next replica

  KAL-TEN-027 @automated
  Scenario: A session of a family that is gone or moved signs out
    Given I am signed in to a family in this browser
    When the family is deleted, or the registry is rebuilt so that its id names another schema
    Then the next page I open sends me to the sign-in page, with no error
      And the API answers 401 to this browser, reads and writes alike
    When I sign in again
    Then I am in the family the registry has for me now
```

## Feature: Instance administration

The instance administrator of [ADR-38](adr/038-postgresql-only-one-tenancy-layout.md) §5:
families, registration, logins, without a terminal
([`instance-admin-panel`](plans/archive/instance-admin-panel.md)). The `/admin` page and
`kaleta-admin` go through one service, and every action leaves an audit row.

```gherkin
Feature: Instance administration
  As whoever runs a Kaleta instance
  I want to create and close families and help members who are locked out
  So that I never need a shell, and never see a family's data

  KAL-ADM-001 @automated
  Scenario: Only an instance administrator may administer the instance
    Given a local instance whose administrator is "admin@example.com"
    And a member "ania@example.com" of another family
    When "ania@example.com" asks for the administrator's tools
    Then the answer is "not found"
    And on a Supabase instance the administrators are the addresses in KALETA_INSTANCE_ADMINS

  KAL-ADM-002 @automated
  Scenario: The administrator creates a family with a one-time password for its owner
    Given a local instance with registration "closed"
    When the administrator creates the family "Kowalscy" for "jan@example.com"
    Then a password for "jan@example.com" is shown once
    And "Kowalscy" is listed with owner "jan@example.com", 1 member and no sign-in yet
    And "jan@example.com" signs in with that password into the family "Kowalscy"
    And the password must be changed at the next sign-in

  KAL-ADM-003 @automated
  Scenario: Suspending, resuming and deleting a family
    Given the family "Kowalscy" owned by "jan@example.com"
    When the administrator suspends it
    Then "jan@example.com" cannot sign in
    When the administrator resumes it
    Then "jan@example.com" can sign in again
    When the administrator deletes it typing "Kowalsk"
    Then nothing is deleted
    When the administrator deletes it typing "Kowalscy"
    Then the family's schema, its registry rows and the login "jan@example.com" are gone

  KAL-ADM-004 @automated
  Scenario: Resetting a member's password signs their browsers out
    Given "jan@example.com" is signed in to their family
    When the administrator resets the password of "jan@example.com"
    Then a new password is shown once, and the old one no longer signs in
    And every browser session of "jan@example.com" is signed out
    And the new password must be changed at the next sign-in

  KAL-ADM-005 @automated
  Scenario: Administrators promote and demote, but the last one stays
    Given "admin@example.com" is the only administrator
    When the administrator makes "jan@example.com" an administrator
    Then both are administrators
    When "admin@example.com" stops being one
    Then "jan@example.com" is the only administrator
    And "jan@example.com" cannot stop being one, nor be disabled

  KAL-ADM-006 @automated
  Scenario: Every administrator action leaves an audit row without the target's e-mail
    Given an administrator who suspends a family, resets a password and opens registration
    Then the audit trail holds one row per action, newest first
    And each row names the administrator, the action and the family or login by number
    And no row holds the e-mail address of the family or login acted on
    And a "kaleta-admin" action is recorded with no administrator

  KAL-ADM-007 @automated
  Scenario: The administrator's page is in the navigation of administrators only
    Given a local instance whose administrator is "admin@example.com"
    When "admin@example.com" signs in
    Then the navigation has "Administration"
    When a member of another family signs in
    Then the navigation has no "Administration" and "/admin" answers "not found"

  KAL-ADM-008 @automated
  Scenario: Administrator actions ask for the password again after fifteen minutes
    Given the administrator has not confirmed their password in the last fifteen minutes
    When they suspend a family
    Then they are asked for their password (and a code, with two-factor sign-in on)
    And for the next fifteen minutes no action asks again

  KAL-ADM-009 @automated
  Scenario: A password set by the administrator is changed at the next sign-in
    Given the administrator created "jan@example.com" with a one-time password
    When "jan@example.com" signs in with it
    Then they must choose a new password before any other page opens
    And afterwards they sign in with the new one only

  KAL-ADM-010 @automated
  Scenario: Closed registration shows no sign-up link
    Given the administrator sets registration to "closed" on the administrator's page
    When someone opens the sign-in page
    Then there is no link to sign up

  KAL-ADM-011 @automated
  Scenario: Disabling a member of another family clears that family's cached watermark
    Given the administrator and "jan@example.com" each belong to their own family
    And this process has cached a revocation watermark for each family's member
    When the administrator disables "jan@example.com" from the panel
    Then the watermark forgotten is "jan@example.com"'s own family's, not the administrator's
    And "jan@example.com"'s next page load reads the raised watermark and is signed out
```

## Feature: Household sharing

Up to ten people on one family's data, each with their own login and data passphrase
([`hosted-household-sharing`](plans/archive/hosted-household-sharing.md)). The owner invites,
approves by sealing the household's key to the newcomer's keypair, and removing a member
re-keys the household. The server never holds the key while nobody is unlocked, so
approving and re-keying need the owner unlocked.

```gherkin
Feature: Household sharing
  As parents who run one set of finances together
  We want each of us to sign in to the same ledger with our own login and passphrase
  So that we both keep it up to date, and a member who leaves loses access for real

  KAL-HHS-001 @automated
  Scenario: The owner invites a member with a link
    Given "jan@example.com" owns a household
    When "jan@example.com" invites "ania@example.com"
    Then a link that is good for 72 hours is shown once
    And inviting "ania@example.com" again makes the first link stop working
    And a link that was used, or is older than 72 hours, is refused

  KAL-HHS-002 @automated
  Scenario: The invitee joins and waits for approval without seeing any data
    Given "jan@example.com" invited "ania@example.com"
    When "ania@example.com" opens the link, chooses a password and signs in
    And sets up their own data passphrase
    Then they are a pending member of the household of "jan@example.com"
    And their data stays locked: the payees "Biedronka" and "Orlen" cannot be read in their session

  KAL-HHS-003 @automated
  Scenario: The owner approves and both work on the same ledger
    Given "ania@example.com" is waiting for approval with a passphrase set up
    When "jan@example.com", unlocked, approves them
    Then "ania@example.com" unlocks with their own passphrase and sees "Biedronka" and "Orlen"
    And a payee "Lidl" that they add is seen by "jan@example.com"
    And the members list shows their public-key fingerprint as 8 groups of 4 characters

  KAL-HHS-004 @automated
  Scenario: The owner declines a pending member
    Given "ania@example.com" is waiting for approval
    When "jan@example.com" declines them
    Then they are no longer listed, and the login the invitation made for them is gone

  KAL-HHS-005 @automated
  Scenario: Removing a member re-keys the household
    Given "ania@example.com" is an approved member who is signed in and unlocked
    When "jan@example.com" removes them
    Then every session of "ania@example.com" is signed out and their unlock is forgotten
    And the household's key version goes from 1 to 2, and the old key opens none of its rows
    And "jan@example.com" still reads "Biedronka" and "Orlen" without unlocking again
    And "ania@example.com" can no longer sign in

  KAL-HHS-006 @automated
  Scenario: Removing a member who lost a phone, without re-keying
    Given "ania@example.com" is an approved member
    When "jan@example.com" removes them and chooses not to re-key
    Then they can no longer sign in and the household's key version stays 1

  KAL-HHS-007 @automated
  Scenario: Handing the household to another member
    Given "ania@example.com" is an approved member
    When "jan@example.com" tries to leave the household
    Then they are told to hand it to another member first
    When "jan@example.com" makes "ania@example.com" the owner
    Then "ania@example.com" is the household's only owner and "jan@example.com" a member

  KAL-HHS-008 @automated
  Scenario: A member leaves the household
    Given "ania@example.com" is an approved member who is unlocked
    When they leave the household
    Then they can no longer sign in, and the household is re-keyed

  KAL-HHS-009 @automated
  Scenario: A household has at most ten members, invitations included
    Given a household with KALETA_HOUSEHOLD_MAX_MEMBERS at its default
    And its owner and 9 open invitations
    When the owner invites one more person
    Then the invitation is refused with "at most 10 members"

  KAL-HHS-010 @automated
  Scenario: A member who lost passphrase and recovery code starts over
    Given "ania@example.com" is an approved member
    When they reset their keys
    Then they are pending again, set up a new passphrase, and are approved again
    And they see "Biedronka" and "Orlen" with their new passphrase

  KAL-HHS-011 @automated
  Scenario: A hosted invitee joins by the e-mail address the provider verified
    Given "jan@example.com" invited "ania@example.com" on an instance with Supabase Auth
    When "ania@example.com" signs up there and signs in for the first time
    Then they are a pending member of the household of "jan@example.com", not the owner of a new one
    And a local login typed with the same address joins nothing without the link

  KAL-HHS-012 @automated
  Scenario: A removed member who is invited again starts over
    Given "ania@example.com" was removed from the household
    When "jan@example.com" invites them again and they sign in
    Then they are pending, with no keys, until they set up a passphrase and are approved

  KAL-HHS-013 @automated
  Scenario: Two people share a household in the browser
    Given "jan@example.com" set up the instance, chose a data passphrase and added the payee "Biedronka"
    When they invite "ania@example.com" on Settings → Household and pass the link on
    And "ania@example.com" opens it, chooses a password and sets up their own data passphrase
    Then they see "Waiting for jan@example.com to approve you." and their key fingerprint, and no data
    When "jan@example.com" sees the same fingerprint, approves and types their data passphrase
    Then "ania@example.com" unlocks with their own passphrase and sees "Biedronka"
    And the payee "Lidl" they add is seen by "jan@example.com"
    When "jan@example.com" removes them with the household re-keyed
    Then the next page of "ania@example.com" is the login page, where they can no longer sign in
    And "jan@example.com" still sees "Biedronka" and "Lidl" without unlocking again

  KAL-HHS-014 @automated
  Scenario: An invitation link works once
    Given "ania@example.com" joined through their invitation link
    When anyone opens that link again
    Then the page says "This invitation no longer works" and asks for nothing

  KAL-HHS-015 @automated
  Scenario: The history says which member made each change
    Given "jan@example.com" and "ania@example.com" share a household
    When "ania@example.com" adds the payee "Lidl"
    Then Settings → History in the browser of "jan@example.com" shows "ania" beside that change
    And the changes "jan@example.com" made show "jan"

  KAL-HHS-016 @automated
  Scenario: The ledger says who added each transaction
    Given "jan@example.com" added the expense "Biedronka" and "ania@example.com" added "Lidl"
    When "jan@example.com" filters the transactions by "Added by" "ania"
    Then only "Lidl" is listed
    And a family of one sees no "Added by" column or filter

  KAL-HHS-017 @automated
  Scenario: A save over another member's change is refused
    Given "jan@example.com" and "ania@example.com" opened the same transaction to edit
    When "ania@example.com" saves their change first
    And "jan@example.com" saves theirs
    Then "jan@example.com" is told "ania" changed it a moment ago, and the row keeps the change of "ania"
    When "jan@example.com" reloads the transaction and saves again
    Then the save goes through

  KAL-HHS-018 @automated
  Scenario: The wizard says its progress belongs to the household
    Given "jan@example.com" and "ania@example.com" share a household
    When "jan@example.com" opens the wizard
    Then it says the steps are shared: a step one of them completes is done for everyone

  KAL-HHS-019 @automated
  Scenario: Only the owner's browser session changes the household
    Given "ania@example.com" is an approved member of the household of "jan@example.com"
    When "ania@example.com" invites, removes, declines or hands the household over
    Then each is refused as not the owner's to do
    And a member id of another family is not found
    And a bearer token, no session, or a write without the session's CSRF token changes nothing
    And approving locks after five wrong passphrases for this owner only, and refuses while the
      attempt counter cannot be reached

  KAL-HHS-020 @automated
  Scenario: Handing the household over needs a fresh two-factor code
    Given "jan@example.com" has two-factor on and last gave a code more than 10 minutes ago
    When they make "ania@example.com" the owner
    Then it is refused until they give a code, and then goes through
```

## Feature: Data encryption (user-held passphrase)

[ADR-35](adr/035-hosted-multi-tenancy-and-user-held-encryption.md) and the
`hosted-field-encryption` plan: every column of user-written text is stored
as ciphertext under a data key that only a member's data passphrase (or
recovery code) opens. Always on: since ADR-38 `KALETA_ENCRYPTION=off` is
accepted only with `KALETA_DEBUG=true`. Amounts, dates,
currencies and types stay readable so SQL can still add them up.

```gherkin
Feature: Data encryption (user-held passphrase)
  As someone keeping my finances in Kaleta
  I want my data encrypted with a key only I hold
  So that whoever runs the server, or gets hold of its database, cannot read it

  KAL-ENC-001 @automated
  Scenario: What I write is stored as ciphertext
    Given an account with encryption on, unlocked
    When I record a transaction described "Rent to Mr Kowalski, flat 7"
    Then the database column holds bytes that do not contain "Kowalski"
    And the API lists the transaction with its description as I wrote it

  KAL-ENC-002 @automated
  Scenario: Choosing the data passphrase at the first sign-in
    Given a user signing in for the first time on an install with encryption on
    Then I am asked to choose a data passphrase before any page with data
    And a passphrase of "too short" is refused with "Choose a passphrase of at least 12 characters."
    When I choose "our household passphrase" and repeat it
    Then my recovery code is shown once, with "Copy" and "Download"
    And "Continue" stays disabled until I tick "I have saved my recovery code"
    When I tick it and continue
    Then I am in the app

  KAL-ENC-003 @automated
  Scenario: Unlocking after signing in
    Given I have chosen my data passphrase
    When I sign in again
    Then every page sends me to "Unlock your data" first
    When I type my data passphrase
    Then I continue to the page I asked for

  KAL-ENC-004 @automated
  Scenario: A wrong passphrase does not unlock
    Given I am on "Unlock your data"
    When I type a passphrase that is not mine
    Then I see "That passphrase does not unlock your data."
    And I stay on the unlock page

  KAL-ENC-005 @automated
  Scenario: Setting a new passphrase with the recovery code
    Given I have forgotten my data passphrase but kept my recovery code
    When I choose "Forgot it? Use your recovery code" on the unlock page
    And I type the code, in any case, and a new passphrase twice
    Then my data unlocks
    And a new recovery code is shown once, and the one I used no longer works
    And only the new passphrase unlocks from then on

  KAL-ENC-006 @automated
  Scenario: Changing the data passphrase
    Given I am unlocked
    When I change my data passphrase in Settings → Security, giving the current one
    Then I see "Data passphrase changed."
    And only the new passphrase unlocks from then on
    And my recovery code still works
    But a wrong current passphrase is refused at its field with
      "That is not your current data passphrase."
    And a new passphrase that is my login password is refused
    And five wrong current passphrases make me wait, and a too-short new one costs no try
    And past a right current passphrase, at most three changes an hour are checked,
      successful ones included, so the login password cannot be guessed through it

  KAL-ENC-007 @automated
  Scenario: Locking
    Given I am unlocked
    When I choose "Lock now" in Settings → Security, or sign out
    Then the next page asks for my data passphrase again
    And an API request on my behalf is refused with 423 and error code "tenant_locked"

  KAL-ENC-008 @automated
  Scenario: The privacy page says what is encrypted
    Given an install with encryption on
    When I open Settings → Privacy
    Then "What is encrypted" says nobody running the server can read what any transaction was for
    And it says they can see the shape of my account: amounts, dates, types and currencies

  KAL-ENC-009 @removed
    # Removed by ADR-38 (postgres-only B2b): encryption is always on, and setting up the
    # first passphrase encrypts whatever a family held before (KeyService.setup).
  Scenario: Switching encryption on for an existing self-hosted database
    Given a self-hosted database with data written while encryption was off
    When the owner runs "scripts/encrypt_database.py" with KALETA_ENCRYPTION=passphrase
    Then a backup is written first
    And the recovery code is printed once
    And every stored text is ciphertext that the chosen passphrase opens
    When the owner runs it again with "--decrypt"
    Then every stored text is plain again and the key material is gone

  KAL-ENC-010 @automated
  Scenario: The data export is readable, and a restore encrypts it again
    Given an unlocked account with encryption on
    When I export my data from Settings → Data
    Then the export holds my payee names as I wrote them
    When I restore that export
    Then the database holds ciphertext again and looking the payees up by name still works
    And a restore after which no key holder remains is refused and changes nothing

  KAL-ENC-011 @automated
  Scenario: Two families unlocked in one process never cross keys or rows
    Given two families signed in and unlocked on the same server process, each
      with its own data passphrase and its own encrypted payees
    When both are read concurrently, each in its own request context
    Then each read returns only its own family's payees, every time
    And reading one family's rows under the other family's key fails to decrypt
      rather than returning anything

  KAL-ENC-012 @automated
  Scenario: An unlock follows the browser to another replica without the passphrase
    Given two app replicas sharing one Valkey
    And I unlocked my data on the first replica
    When my next request reaches the second replica
    Then the second replica rebuilds my data key from my browser's key cookie
      and I am not asked for the passphrase
    And a different key cookie, another session's entry or an expired one rebuilds nothing
    And the wrapped key in Valkey expires no later than the session's idle limit

  KAL-ENC-013 @automated
  Scenario: Locking or signing out everywhere reaches every replica
    Given two app replicas sharing one Valkey
    And I unlocked my data and used both replicas
    When I lock on one replica
    Then the other replica asks for the passphrase on my next request too
    When I sign out everywhere instead
    Then every replica drops my unlocks, and other members' unlocks stay

  KAL-ENC-014 @automated
  Scenario: Re-keying a household reaches every replica
    Given two app replicas sharing one Valkey and a household unlocked on both
    When the owner's replica freezes the household to re-key it
    Then the other replica treats every member of the household as locked
    And after the re-key no replica serves the old data key

  KAL-ENC-015 @automated
  Scenario: Without Valkey, or with Valkey down, nothing is shared and nothing opens
    Given an app with no KALETA_REDIS_URL
    Then an unlock is never bound and no key cookie opens anything
    Given an app whose Valkey stops answering
    Then sessions it cannot check read as locked rather than staying unlocked

  KAL-ENC-016 @automated
  Scenario: Too many wrong passphrases make the member wait
    Given I am signed in and on the unlock page
    When I type a wrong passphrase or recovery code 10 times
    Then I am told "Too many wrong attempts. Try again in {seconds} seconds."
      and no further attempt is tried until the wait is over
    And another member signing in from another address is not held up
    And after 30 wrong attempts from one address every member there waits
    And when the attempt counter cannot be reached, no attempt is tried

  KAL-ENC-017 @automated
  Scenario: Replacing the recovery code
    Given I am unlocked
    When I ask for a new recovery code in Settings → Security, giving my data passphrase
    Then a new recovery code is shown once, and it sets a new passphrase on the unlock page
    But a wrong passphrase gets no code, and five wrong ones make me wait

## Feature: Demo instance

```gherkin
Feature: Demo instance banner
  As a visitor on the public demo
  I want a clear notice that data resets daily
  So that I do not treat the instance as my private ledger

  KAL-PLT-001 @automated
  Scenario: Demo banner is visible and dismissible within a session
    Given KALETA_DEMO is true
    And I am signed in
    When I open the dashboard
    Then I see "Demo instance — data resets daily."
    When I dismiss the demo banner
    Then the demo banner stays hidden on the next page in the same session

  KAL-PLT-002 @automated
  Scenario: Demo reset script restores the published demo credentials
    Given an instance with an empty registry and local logins
    And KALETA_DEMO is true
    When I run `uv run python scripts/reset_demo.py`
    Then the command exits successfully
    And "demo@kaleta.app" can sign in with password "demo-kaleta"
    And the demo family holds seeded demo data
```

## Feature: Example seed data

```gherkin
Feature: Payees and tags in the example data
  As someone trying Kaleta out on seeded data
  I want merchants and tags on the example transactions
  So that the Payees page, the by-payee report and the tag chips
  are not empty on a fresh install

  KAL-PLT-003 @automated
  Scenario: Seeded transactions name their merchant
    Given an empty configured database
    When I run `uv run python scripts/seed.py`
    Then the ledger has at least 25 payees
    And every payee has at least 3 transactions
    And the top-payees report for the seeded window is not empty

  KAL-PLT-004 @automated
  Scenario: Seeded transactions carry the canonical tags
    Given an empty configured database
    When I run `uv run python scripts/seed.py`
    Then every expense carries either the "Card" or the "Cash" tag
    And both legs of every internal transfer carry the "Transfer" tag
    And every subscription expense carries "Subscription" and "Recurring"
    And no income row is tagged
```

```gherkin
Feature: Planned transactions in the example data
  As someone trying Kaleta out on seeded data
  I want recurring commitments already planned
  So that the payment calendar, the upcoming widget and the forecast
  are not empty on a fresh install

  KAL-PLT-005 @automated
  Scenario: Seeded planned transactions fill the next 60 days
    Given an empty configured database
    When I run `uv run python scripts/seed.py`
    Then the ledger has at least 12 planned transactions
    And every planned transaction is active and repeats every 1 interval
    And the payment calendar has occurrences on at least 9 distinct days
      in the next 60 days
    And the planned salary is among them as income
```

```gherkin
Feature: Per-feature example data
  As someone trying Kaleta out, or demonstrating it
  I want to fill one feature at a time with example data
  So that I can see a page working without wiping what I already entered,
  and pressing the button twice cannot double my rows

  KAL-PLT-006 @automated
  Scenario: Seed everything fills every feature exactly once
    Given an empty configured database
    When I seed every feature
    Then every seeded table has at least one row
    When I seed every feature again
    Then every feature reports that it was left alone
    And no table's row count has changed

  KAL-PLT-007 @automated
  Scenario: Seeding one feature leaves the others alone
    Given an empty configured database
    When I seed only "Accounts & institutions"
    Then the accounts and institutions tables have rows
    And the transactions, budgets, categories and planned transaction tables
      are still empty

  KAL-PLT-008 @automated
  Scenario: The CLI and the Settings button produce the same dataset
    Given two empty configured databases
    When I run `uv run python scripts/seed.py` against the first
    And I seed every feature through the registry against the second
    Then both databases hold the same number of rows in every seeded table

  KAL-PLT-009 @automated
  Scenario: Replacing example data takes what stands on it
    Given a database seeded with every feature
    And foreign keys are enforced
    When I replace the example data for "Accounts & institutions"
    Then the transactions, planned transactions and reserve funds are
      rewritten with them
    And features that do not stand on the accounts are untouched
    And every seeded table holds the same number of rows as before

  KAL-PLT-010 @automated
  Scenario: A new family's subscriptions tree is not example data
    Given a new family holding only the subscriptions tree its schema starts with
    When I seed "Categories, tags & payees"
    Then the categories are seeded, not left alone
    And there is still exactly one subscriptions root
    And the Polish subscription children are filed under it

  KAL-PLT-011 @automated
  Scenario: Seeding a family that already holds the canonical tags does not fail
    Given a new family whose schema already carries the eight canonical tags
    When I seed "Categories, tags & payees"
    Then the seeding succeeds instead of failing on the tag uniqueness constraint
    And each canonical tag still exists exactly once, not duplicated
```

## Feature: Anonymous error events

```gherkin
Feature: Anonymous error events
  As a maintainer of a hosted Kaleta instance
  I want anonymous error events with user-visible IDs
  So that users can optionally share a trace without exposing financial data

  KAL-OBS-001 @automated
  Scenario: Server-side Kaleta errors produce a persisted anonymous event
    Given KALETA_EVENTS_ENABLED is true
    When a server-side KaletaError is recorded through EventService
    Then the event payload contains no free-text PII fields
    And the event can be looked up by its short event_id

  KAL-OBS-002 @automated
  Scenario: Validation errors are not captured as anonymous events
    Given KALETA_EVENTS_ENABLED is true
    When a ValidationError occurs
    Then anonymous event capture is skipped

  KAL-OBS-003 @automated
  Scenario: Retention purge deletes events older than the configured window
    Given an app event older than the retention window exists
    When the retention purge runs
    Then the old event is deleted

  KAL-OBS-004 @automated
  Scenario: On the registry layout the retention purge visits every active family
    Given two active families each hold an app event 30 days old and one from today
    And a third, suspended family holds an app event 30 days old
    When the retention purge runs with a 7-day window
    Then each active family keeps only today's event
    And the suspended family's event is left until the family is resumed
  KAL-OBS-005 @automated
  Scenario: A member who opts out leaves no event behind an API failure
    Given KALETA_EVENTS_ENABLED is true
    And I turned off "Capture anonymous error events" in Settings → Privacy & diagnostics
    When a request of my browser fails with a server error
    Then the error answer carries no event id
    And this holds for an unexpected exception as well as for a domain error
```

## Feature: Bug reports

```gherkin
Feature: Bug reports
  As a user who just hit a failure
  I want to describe what happened without leaving the app
  So that the maintainer gets my words, not only an error id

  KAL-BUG-001 @automated
  Scenario: Reporting a problem from the error tray
    Given an error has been shown with an event id
    When I click "Report" and describe what I was doing
    Then the report is filed and its report id is shown
    And the report carries the event id from that error

  KAL-BUG-002 @automated
  Scenario: Log lines are attached only when the user asks
    Given the report dialog is open with the attach-logs box unticked
    When I send the report
    Then the stored report holds no log excerpt

  KAL-BUG-003 @automated
  Scenario: An error id leads to the log lines around it
    Given structured JSON logging is enabled
    When an API request fails and an event id is issued
    Then a log line carries both that event id and the request id
    And no log line carries the query string of the request

  KAL-BUG-004 @automated
  Scenario: A user can withdraw a report they filed
    Given I filed a report from this account
    When I delete it in Settings → Privacy & diagnostics
    Then it no longer appears among my reports

  KAL-BUG-005 @automated
  Scenario: A filed report reaches the maintainer
    Given KALETA_BUG_REPORT_WEBHOOK points at a webhook
    When a report is filed with log lines attached
    Then the webhook receives the report JSON without the log excerpt
    # What an n8n flow does with it (a GitHub issue, an e-mail) is the flow's own.

  KAL-BUG-006 @automated
  Scenario: Filing is refused while problem reports are off
    Given KALETA_BUG_REPORTS_ENABLED is false
    When I send a report
    Then it is refused and nothing is stored
    But I still see my earlier reports in Settings → Privacy & diagnostics
    And I can still withdraw them

  KAL-BUG-007 @automated
  Scenario: A member files at most five reports an hour
    Given I filed five reports in the last hour
    When I withdraw one and send another
    Then it is refused
    And a second browser signed in as me is refused too
```

## Feature: Settings — Data safety

```gherkin
Feature: Settings — Data safety
  As a user
  I want destructive data actions to require explicit confirmation
  So that I cannot accidentally wipe or lose my financial records

  KAL-SET-013 @automated
  Scenario: Wipe requires typing DELETE — wrong text keeps the action disabled
    Given I am on the Settings page, Data tab
    When I open the "Clear all data" confirmation dialog
    Then the confirm wipe button is disabled
    When I type "delete" in the confirmation field
    Then the confirm wipe button remains disabled
    And my existing accounts and transactions are unchanged

  KAL-SET-014 @automated
  Scenario: Backup export produces a downloadable file
    Given I have at least one account with transactions
    And I am on the Settings page, Data tab
    When I click "Export backup"
    Then a ZIP file download starts
    And the filename matches the pattern "kaleta_backup_*.zip"
    And the archive metadata records the current alembic revision
    And every table of the family's data is included in the archive
    And no login, password hash, API token or second factor is in it

  KAL-SET-015 @automated
  Scenario: Restore from a backup file restores the full database
    Given I exported a backup containing rows in every ORM table
    And I cleared all data from the database
    And I am on the Settings page, Data tab
    When I upload the backup ZIP and confirm restore
    Then every table's row count matches the backup
    And every value reads back as it did before, encrypted columns included
    And a row that names a member this family does not have comes back without that member

  KAL-SET-016 @automated
  Scenario: Restore refuses a backup from a different schema revision
    Given I have a backup ZIP whose alembic_revision does not match this app
    And I am on the Settings page, Data tab
    When I upload the backup ZIP and confirm restore
    Then restore fails with a clear schema-mismatch error
    And my existing data is unchanged
    When I upload a file that is not a ZIP, or a damaged backup
    Then restore fails with "The file is not a ZIP archive." or "The backup is damaged and cannot be read. Your data is unchanged."
    And my existing data is unchanged
    When I restore a backup that carries an API token of its own and no second factor
    Then the family's API tokens, second factors and logins are as they were

  KAL-SET-017 @removed
    # Removed by ADR-38 (postgres-only B2b): the SQLite backup scheduler is gone; a PostgreSQL server is backed up by its own tools.
  Scenario: Scheduled VACUUM backup writes a timestamped file and respects retention
    Given I am using an on-disk SQLite database
    And the backup directory is configured with retain K of 2
    When the scheduled backup runs three times
    Then each run creates a file matching "kaleta-*.db" under the backup directory
    And exactly 2 backup files remain after retention

  KAL-SET-018 @removed
    # Removed by ADR-38 (postgres-only B3): there is no SQLite connection to set pragmas on.
  Scenario: SQLite connections enable foreign keys and WAL
    Given the app is configured with an on-disk SQLite database
    When a new database connection is opened
    Then PRAGMA foreign_keys is 1
    And PRAGMA journal_mode is wal
    And PRAGMA busy_timeout is 5000
    And PRAGMA synchronous is 1

  KAL-SET-030 @automated
  Scenario: A SQLite database URL is refused at start-up
    Given KALETA_DB_URL is "sqlite:///kaleta.db"
    When Kaleta reads its settings
    Then it refuses to start with a message naming PostgreSQL 16+ and ADR-38
    And a "postgresql://" URL is accepted and rewritten to the asyncpg driver

  KAL-SET-031 @automated
  Scenario: Settings are read from secret files under /run/secrets
    Given /run/secrets holds "kaleta_db_url" and "kaleta_secret_key"
    When Kaleta reads its settings
    Then KALETA_DB_URL and KALETA_SECRET_KEY take the files' contents, trailing newline dropped
    And an environment variable of the same name still wins over its file

  KAL-SET-032 @automated
  Scenario: The ledger opens on the rows-per-page and grouping chosen in Settings
    Given I set the transactions list to 200 rows per page, grouped by month
    When I open the Transactions page
    Then the ledger's page-size control shows 200
    And the grouping toggle is set to Month
    # The ledger's own selector and toggle still override for the session.

  KAL-SET-019 @removed
    # Removed by ADR-38 (postgres-only B2b): a family schema is upgraded by the start-up migration of the registry layout.
  Scenario: Configured database auto-upgrades to alembic head on start
    Given I have an on-disk SQLite database stamped at an older alembic revision
    And a backup directory is configured
    When ensure_schema_current runs for that database
    Then a kaleta-*.db safety copy exists under the backup directory
    And the database alembic revision matches the installed head

  KAL-SET-020 @automated
  Scenario: Full ledger CSV export downloads all transactions
    Given I have transactions dated "2026-01-15" for account "Checking" category "Food"
    When I export the ledger CSV from Settings → Data
    Then the CSV header is "date,type,amount,currency,account,category,payee,description,tags,is_internal_transfer"
    And a row contains "2026-01-15", "expense", "12.50", "Checking", "Food", and "Groceries"

  KAL-SET-021 @removed
    # Removed by ADR-38 (postgres-only B2b): there is no first-run database choice and no config.json.
  Scenario: Recommended first-run path creates the default SQLite database
    Given the app is not yet configured
    When I activate the recommended database location
    Then ~/.kaleta/config.json stores a sqlite+aiosqlite URL for kaleta.db
    And the database alembic revision matches the installed head

  KAL-SET-022 @removed
    # Removed by ADR-38 (postgres-only B2b): there is no unconfigured state for the API to refuse.
  Scenario: API rejects requests before first-run setup
    Given the app is not yet configured
    When I GET "/api/v1/accounts/" without completing setup
    Then the response status is 503
    And the JSON error code is "setup_required"

  KAL-SET-023 @removed
    # Removed by ADR-38 (postgres-only B2b): the SQLite backup scheduler is gone, and config.json with it.
  Scenario: Scheduled backup snapshots the active database from config.json
    Given ~/.kaleta/config.json points at an on-disk SQLite database at a non-default path
    And KALETA_DB_URL still points at the environment default path
    When the scheduled backup runs once
    Then a kaleta-*.db snapshot is written of the config.json database
    And no ValidationError is raised for the environment default path

  KAL-SET-024 @automated
  Scenario: Privacy tab exposes anonymous event capture controls
    Given I am signed in
    When I open Settings and select the Privacy & diagnostics tab
    Then I see a toggle for anonymous error event capture
    And I see a Copy session ID control

  KAL-SET-025 @automated
  Scenario: Features tab exposes transfer pairing thresholds
    Given I am signed in
    When I open Settings and select the Features tab
    Then I see transfer pairing day and amount tolerance controls

  KAL-SET-026 @automated
  Scenario: The upcoming-planned window is a three-way Features knob
    Given I am signed in
    When I open Settings and select the Features tab
    Then I see "Show upcoming planned transactions" offering Off, 7 days and 30 days
    And 7 days is the option in force until I pick another
    And picking "30 days" survives a reload of the Settings page
```

## Feature: Settings — weekly grouping and the debug panel

```gherkin
Feature: Settings — weekly grouping and the debug panel
  As someone reading weekly subtotals, or filing an issue about them
  I want to choose where a week starts, and to hand over my setup in one paste
  So that the figures are bucketed the way I read them and a bug report
  does not turn into twenty questions

  KAL-SET-027 @automated
  Scenario: Weekly grouping is a General knob that survives a reload
    Given I am signed in
    When I open Settings and select the General tab
    Then I see "Weekly grouping" offering "Monday to Sunday (ISO)" and
      "In sevens from the 1st"
    And "Monday to Sunday (ISO)" is the option in force until I pick another
    And picking "In sevens from the 1st" survives a reload of the Settings page

  KAL-SET-028 @automated
  Scenario: The debug panel is behind KALETA_DEBUG
    Given KALETA_DEBUG is true
    And I am signed in
    When I open Settings and select the About tab
    Then I see a "Debug info" section with a "Copy debug info" button
    And expanding its details lists the versions and the settings in force
    And the secret key is shown as "***"

  KAL-SET-029 @automated
  Scenario: The copied debug report is Markdown that carries no secret
    Given a configured instance
    When the debug report is built
    Then it is a multi-line Markdown block headed "Kaleta debug info"
    And the secret key row reads "***"
    And the configured secret key appears nowhere in the block

  KAL-SET-033 @automated
  Scenario: Example data lives in one card, not two
    Given I am on Settings → Data
    Then there is a single "Example data" card
    And it holds the per-feature buttons, "Seed everything", and the one
      destructive "Populate with example data" reset below them
    And there is no separate "Demo data" card
    And "Clear all data" sits with Backup/Restore under "Backups & clearing"
    And opening the reset asks to confirm before it overwrites anything

  KAL-SET-034 @automated
  Scenario: The ledger's preferences read the same through the API as in Settings
    Given I chose 200 rows per page and grouping by month in Settings
    When my browser reads its session from the API
    Then it says 200 rows per page and "month"
    And a value an older version stored that is not on offer reads as the default
    When a page saves 100 rows per page and no grouping through the API
    Then Settings shows 100 and None

  KAL-SET-035 @automated
  Scenario: The API refuses a ledger preference that is not on offer
    Given I am signed in
    When a page saves 25 rows per page, a grouping by year, 14 upcoming days,
      a week that starts on Sunday, or a default account of another family
    Then it is refused, the account with "Account 2 not found." at its field
    And none of the preferences in that request is kept
```

## Feature: Currency rates — NBP Table A

```gherkin
Feature: Currency rates — NBP Table A
  As a user with foreign-currency accounts
  I want optional NBP mid rates against PLN, fetched once for the whole instance
  So that net worth stays accurate without paid FX APIs or mandatory network

  KAL-FXR-001 @automated
  Scenario: Fetching NBP Table A stores one mid per currency for the instance
    Given the NBP Table A API returns mid 4.2500 for EUR and mid 3.9000 for USD on effective date 2024-07-22
    When I import the latest NBP rates
    Then public.nbp_rates holds EUR at 4.250000 and USD at 3.900000 for 2024-07-22
    And a family's rate on 2024-07-22 is 4.250000 for EUR→PLN and 0.235294 for PLN→EUR
    And 3.900000 for USD→PLN and 0.256410 for PLN→USD
    When I import the same table again
    Then no row is added

  KAL-FXR-002 @automated
  Scenario: Offline NBP fetch fails soft without crashing
    Given the NBP Table A HTTP call raises a network error
    When I import the latest NBP rates
    Then an ExternalServiceError is raised with a clear offline message
    And no nbp_rates rows are written

  KAL-FXR-003 @automated
  Scenario: The instance's NBP fetch is opt-in and defaults to off
    Given KALETA_NBP_FETCH is not set
    When the instance starts
    Then no HTTP request is made to NBP
    When KALETA_NBP_FETCH is true
    Then the instance fetches NBP Table A at start-up and once a day
    And a failed fetch is logged, not raised

  KAL-FXR-004 @automated
  Scenario: A family's own rate wins its day, a later NBP rate wins after it
    Given NBP has published EUR at mid 4.2500 on 2024-07-22
    And my family recorded EUR→PLN at 4.3000 on 2024-07-22 and at 4.1000 on 2024-07-19
    Then the EUR→PLN rate on 2024-07-22 is 4.300000
    When NBP publishes EUR at mid 4.2800 on 2024-07-23
    Then the EUR→PLN rate on 2024-07-23 is 4.280000
    And the rate history for EUR→PLN is 4.100000, 4.300000, 4.280000
    And the rate list marks the NBP rows as the instance's, which no family can delete

  KAL-FXR-005 @automated
  Scenario: The manual NBP fetch is throttled per instance after a success
    Given the manual NBP fetch succeeded just now for the instance
    When a user presses "Fetch NBP rates" again within 15 minutes
    Then no request is made to NBP
    And the user is told the next refresh is available in about 15 minutes
    When 15 minutes have passed
    Then pressing "Fetch NBP rates" fetches from NBP again

  KAL-FXR-006 @automated
  Scenario: A rate typed by hand is stored with its inverse, and one that cannot be is refused
    Given I have an account in EUR and count in PLN
    When I add the rate 4,10 for EUR on 2024-07-19 and keep "Also store inverse rate"
    Then the rate list shows 1 EUR = ? PLN at 4.100000 on 2024-07-19
    And PLN→EUR is stored at 0.243902
    When I add a rate without a date, or with PLN on both sides
    Then the form says what is wrong at that field and nothing is stored
```

## Feature: Housekeeping — Duplicate transactions

Two bank exports of the same month, or a re-import, leave the ledger with
duplicate transactions. Housekeeping detects them and lets the user merge a
group down to one keeper. The keeper must not lose a link a duplicate carried.

```gherkin
Feature: Housekeeping — Duplicate transactions
  As a user
  I want merging duplicate transactions to keep their links
  So that a merge never drops a fund payment or a planned-occurrence posting

  KAL-DUP-001 @automated
  Scenario: Merging duplicate transactions keeps a duplicate's fund and plan links
    Given two duplicate transactions for the same expense
    And the keeper has no irregular-fund item and no planned occurrence
    And the other is booked against an irregular-fund item and a planned occurrence
    When I merge them keeping the one without those links
    Then the kept transaction is booked against that irregular-fund item
    And the kept transaction posts that planned occurrence
    And the duplicate is removed

  KAL-DUP-002 @removed
    # Replaced by KAL-DUP-011: two rows that settle different things are two payments.
  Scenario: A merge never overwrites a link the keeper already has
    Given two duplicate transactions each booked against a different irregular-fund item
    When I merge them
    Then the kept transaction keeps its own irregular-fund item
    And the duplicate is removed

  KAL-DUP-003 @automated
  Scenario: Merging duplicate transactions keeps a duplicate's gift link
    Given two duplicate transactions for the same expense
    And the keeper settles no gift
    And the other settles a gift
    When I merge them keeping the one without a gift link
    Then the kept transaction settles that gift
    And the duplicate is removed

  KAL-DUP-004 @automated
  Scenario: Merging duplicate transactions corrects the balance
    Given a payment of 41.50 is in an account twice, so its balance is -83.00
    When I merge the two in Housekeeping, keeping the second one
    Then only the second one is left
    And the balance of the account is -41.50

  KAL-DUP-005 @automated
  Scenario: Duplicates of a transfer
    Given the outgoing side of a transfer is in an account twice, and only one is linked
    When I merge the two, keeping the one that is not linked
    Then it is linked with the incoming side, and both balances are right
    But two whole transfers are not merged by one side

  KAL-DUP-006 @automated
  Scenario: The kept transaction takes over what it lacks
    Given the kept transaction has no category, payee or note
    And its duplicate has a split, a payee, a note, a tag and a personal loan
    When I merge them
    Then the kept transaction has all of them

  KAL-DUP-007 @automated
  Scenario: Merging categories moves what named the merged one
    Given the categories "Ogród" and "ogrod" have the same type
    And "ogrod" has a transaction, a categorisation rule and a budget
    When I merge them in Housekeeping, keeping "Ogród"
    Then "ogrod" is gone
    And the transaction, the rule and the budget belong to "Ogród"
    And of two budgets for one month the one of "Ogród" is left

  KAL-DUP-008 @automated
  Scenario: Categories that cannot be merged stay as they are
    Given two categories with one name
    When I merge them in a way that would mix income with spending, remove the root of the
      subscriptions, give one category two subcategories with one name, or make a third level
    Then I am told what to do instead
    And no category has changed

  KAL-DUP-009 @automated
  Scenario: A merge from an old page deletes nothing
    Given two transactions are listed as duplicates in Housekeeping
    And somebody has merged, deleted or changed one of them since
    When I merge them
    Then I am told that nothing was merged
    And the list is read again

  KAL-DUP-010 @automated
  Scenario: More duplicates than one page shows
    Given 101 groups of categories have one name each
    When I open the Housekeeping page
    Then I see 100 of them and how many there are

  KAL-DUP-011 @automated
  Scenario: Payments of two different things are not duplicates
    Given two repayments of 50.00 on one day, each of another loan
    When I open the Housekeeping page
    Then they are not listed as duplicates
    And merging them is refused, as it is for two gifts, two fund items, two holding
      purchases, two planned payments and two transfers

  KAL-DUP-012 @automated
  Scenario: A payment without a description joins no two shops
    Given payments of 50.00 on one day described as "", "BIEDRONKA" and "LIDL"
    And payments of 20.00 on one day described as "Zakup kartą BIEDRONKA" and "Zakup kartą ORLEN"
    When I open the Housekeeping page
    Then no group has both "BIEDRONKA" and "LIDL"
    And the payments of 20.00 are not listed

  KAL-DUP-013 @automated
  Scenario: What a merge of transactions does is told before
    Given a payment of 41.50 is in an account twice
    When I open the Housekeeping page
    Then each of the two shows its account, payee and category
    And when I merge them I read that they may be separate payments
    And that the balance of the account will change by 41.50

  KAL-DUP-014 @automated
  Scenario: One entry of a group is left out of the merge
    Given a payment of 17.00 is in an account three times
    When I open the Housekeeping page
    And I take the tick off one entry that is not the kept one
    And I merge the group
    Then I read that 1 row will be removed and the balance will change by 17.00
    And the kept entry and the one I left out are still there
```

## Feature: Housekeeping — Integrity

```gherkin
Feature: Housekeeping — Integrity
  As a user
  I want to detect orphan foreign-key rows in my SQLite database
  So that I can clean up data left behind by imports or older builds

  KAL-INT-001 @removed
    # Removed by ADR-38 (postgres-only B2b): the SQLite orphan check went with the SQLite single-family layout.
  Scenario: Integrity check reports clean when there are no orphans
    Given I am using SQLite with a consistent database
    When I run the Housekeeping integrity foreign-key check
    Then the result is empty

  KAL-INT-002 @removed
    # Removed by ADR-38 (postgres-only B2b): the SQLite orphan check went with the SQLite single-family layout.
  Scenario: Integrity check lists foreign-key orphans
    Given I am using SQLite
    And an orphan row references a missing parent (foreign keys disabled during insert)
    When I run the Housekeeping integrity foreign-key check
    Then the result includes the orphan table and parent name
```

## Feature: Public API

Automation is a first-class exit: everything the UI can do should be
scriptable with a bearer token, so users can integrate imports, LLMs,
or home automation.

```gherkin
Feature: Public API
  As a user
  I want a documented REST API covering core resources
  So that I can automate and integrate Kaleta with my own tools

  KAL-API-001 @automated
  Scenario: Create a transaction via the API
    Given a valid API bearer token
    When I POST a transaction to /api/v1/transactions
    Then the response is 201 and the transaction appears in the UI

  KAL-API-002 @automated
  Scenario: Read budgets via the API
    Given a valid API bearer token and budgets for the current month
    When I GET /api/v1/budgets for the current month
    Then the response contains the per-category planned amounts

  KAL-API-007 @automated
  Scenario: Read a single year's budgets via the API
    Given a valid API bearer token and budgets for 2025 and 2026
    When I GET /api/v1/budgets?year=2026
    Then the response contains only the 2026 budgets
    And no 2025 budget is returned

  KAL-API-003 @automated
  Scenario: API schema lists every public endpoint
    Given a running instance with the OpenAPI docs enabled (see KAL-SEC-002)
    When I open the OpenAPI documentation endpoint
    Then all public endpoints are listed with request and response schemas

  KAL-API-004 @automated
  Scenario: Unauthenticated health probe reports liveness only
    Given a running instance with a reachable database
    When I GET /api/v1/health without credentials
    Then the response is 200
    And the body is exactly status "ok" and database_ok true
    And it discloses no version, backend, migration state or family ids
    And the response is 503 when the database is unreachable

  KAL-SEC-001 @automated
  Scenario: The health probe discloses by tier, so no family reads another's state
    Given a running instance hosting more than one family
    When an unauthenticated monitor GETs /api/v1/health
    Then it gets liveness only (status and database_ok)
    When a signed-in family caller (a family bearer token or a cookie session) GETs it
    Then it also gets the version, the sign-in backend and whether migrations are pending
    But it does not get the suspended-family ids, the keyring-session count or the pending count
    When an instance administrator GETs it (the KALETA_API_TOKEN env token, or an admin cookie session)
    Then it additionally gets the suspended-family ids and the cross-family counts
    And a family-scoped credential never reaches the administrative tier, whoever owns it

  KAL-SEC-002 @automated
  Scenario: The OpenAPI docs are gated, so a production run does not publish the API surface
    Given a production-shaped run (debug off) with KALETA_API_DOCS unset
    When a client GETs /api-docs or /api-docs/openapi.json
    Then both are 404 — neither the Swagger page nor the schema is served
    When the operator sets KALETA_API_DOCS=true
    Then both are served again and the schema lists every public endpoint
    And in development (debug on) the docs are served by default

  KAL-SEC-003 @automated
  Scenario: A production run warns when it serves the session cookie without Secure
    Given a production-shaped run (KALETA_DEBUG false)
    When the session cookie is served without the Secure attribute (the default)
    Then a start-up warning says the cookie is sent over plain http and to enable it behind TLS
    But the instance still starts (a plain-http run behind a TLS proxy is legitimate)
    And no such warning is logged in development, or when the cookie is already Secure

  KAL-SEC-004 @automated
  Scenario: An oversize upload is rejected server-side, independent of the browser limit
    Given an import upload larger than KALETA_MAX_UPLOAD_BYTES (default 50 MB)
    When it reaches the server handler (a crafted POST can bypass the browser's max_file_size)
    Then the file is rejected before its bytes are read, so it is neither parsed nor queued
    And the reader is told the file is too large
    And an upload at or under the cap is imported as before
    And a file whose name has none of the accepted extensions (.csv, .qif, .mt940, .940,
      .sta, .xlsx) is refused before it is parsed, saying which ones are accepted

  KAL-SEC-005 @automated
  Scenario: The container runs as a non-root user, so an escape does not start as root
    Given the container images we ship (Containerfile and Containerfile.full)
    Then each declares a non-root USER before its start command
    And the k3s Deployment pins runAsNonRoot so the cluster refuses a root container
    And the session volume is mounted under that user's home, not /root

  KAL-SEC-006 @automated
  Scenario: The web app sets security response headers on every response
    Given the web app serves a response (a page, an API reply, or an auth redirect)
    Then it carries a Content-Security-Policy and X-Frame-Options DENY so it cannot be framed
    And it carries X-Content-Type-Options nosniff, a Referrer-Policy and a Permissions-Policy
    And it carries the Spectre site-isolation set: Cross-Origin-Opener-Policy same-origin, Cross-Origin-Embedder-Policy require-corp and Cross-Origin-Resource-Policy same-origin
    And no Cache-Control says public, because the response also carries the session cookie
    But Strict-Transport-Security is sent only when the session cookie is Secure (TLS in front)
    And KALETA_SECURITY_HEADERS_ENABLED false removes the headers for an unusual deploy

  KAL-SEC-007 @automated
  Scenario: An exported CSV carries no cell a spreadsheet would run as a formula
    Given an account "@Konto", an expense category "-Opłaty", a payee "+Sklep" and a tag "@pilne"
    And an expense of 12.50 on 2026-11-03 described "=HYPERLINK(1)" with that payee and tag
    And an expense of 7.00 on 2026-11-04 described "-12.50"
    And an expense of 3.00 on 2026-11-05 described "x;=HYPERLINK(1)" with the tags "2026" and "=1+1"
    When I GET /api/v1/transactions/export
    Then a line is "2026-11-03,expense,12.50,PLN,'@Konto,'-Opłaty,'+Sklep,'=HYPERLINK(1),'@pilne,false"
    And a line is "2026-11-04,expense,7.00,PLN,'@Konto,'-Opłaty,,-12.50,,false"
    And a line is "2026-11-05,expense,3.00,PLN,'@Konto,'-Opłaty,,x;'=HYPERLINK(1),2026;'=1+1,false"
    And the rule is checked at the start of a cell and after every ";", tab, carriage return or line feed in it, because a Polish-locale spreadsheet splits on ";"
    And a segment that starts (past leading spaces and quotes) with "=", "+", "-", "@" or the full-width "＝", "＋", "－", "＠" gets a "'" in front, so "\n=1+1" is written "\n'=1+1" and "＝1+1" is written "'＝1+1"
    And the whole cell is checked too, so "-1\n&HYPERLINK(A1)" is written "'-1\n&HYPERLINK(A1)" though "-1" alone is a figure
    But a figure such as "-12.50", "+9 240.00" or "-22%" is written as it is, also after a ";"
    And the reports and the net worth statement the single-page app writes as CSV follow the same rule

  KAL-API-005 @automated
  Scenario: Reading two-factor status over the API
    Given a valid API bearer token
    When I GET /api/v1/auth/mfa
    Then the response is 200
    And enabled is false and recovery_codes_remaining is 0
    And reenrolment_required and step_up_due are false, and factor is local
    When the user has confirmed a second factor
    And I GET /api/v1/auth/mfa again
    Then enabled is true, enabled_at is a timestamp
    And recovery_codes_remaining is 10
    And step_up_due is true, because a token has no session to give a code in

  KAL-API-006 @automated
  Scenario: Two-factor status is not readable without credentials
    Given a running instance
    When I GET /api/v1/auth/mfa without credentials
    Then the response is 401

  KAL-API-008 @automated
  Scenario: Import a bank statement through the API, as the import page would
    Given a valid API bearer token, an account and the default categories "Zakupy" and "Wpływy"
    And a categorisation rule "LIDL" for the category "Spożywcze"
    When I POST an mBank statement with three rows to /api/v1/imports as the raw body
    Then the response is 201 with imported_count 3 and an import run id
    And the stored descriptions are "LIDL WARSZAWA", "ACME Sp. z o.o. — Wynagrodzenie 03/2024" and "Spółdzielnia Mieszkaniowa — Czynsz marzec"
    And their categories are "Spożywcze", "Wpływy" and "Zakupy"
    When I POST the same file again
    Then the response is 409 naming the earlier import run
    And a repeat carrying the first request's Idempotency-Key returns 200 with the same import run id and imports nothing
    And dry_run=true returns the three rows with their final descriptions and writes nothing
    And a body over KALETA_MAX_UPLOAD_BYTES, or more rows than KALETA_API_IMPORT_MAX_ROWS, is 413
    And a statement whose number matches two accounts is 409, and one with no account is 422
    And an unauthenticated request is 401 before its body is read
    And two simultaneous imports of the file into one account store its rows once

  KAL-API-011 @automated
  Scenario: Keep an irregular fund's items through the API
    Given a valid API bearer token and an irregular fund "Wydatki nieregularne" backed by a savings account
    When I POST item "Ubezpieczenie auta" with yearly amount 1200.00 and due month 3 to /api/v1/reserve-funds/{id}/items
    Then the response is 201 with a monthly contribution of 120.00
    And I POST item "Podatek od nieruchomości" with yearly amount 600.00
    And GET /api/v1/reserve-funds/{id}/items lists "Ubezpieczenie auta" before "Podatek od nieruchomości"
    And with a 300.00 gift planned this year, GET /api/v1/reserve-funds/{id}/plan shows a "gifts" line and a monthly total of 210.00
    When I PUT yearly amount 1500.00 on "Ubezpieczenie auta"
    Then its monthly contribution is 150.00 and its name is unchanged
    When I DELETE "Podatek od nieruchomości"
    Then the response is 204 and the list holds one item
    And an item addressed through another irregular fund, or an unknown fund, is 404
    And the items of an emergency fund are 422

  KAL-API-009 @automated
  Scenario: Pair two rows as one transfer through the API
    Given a valid API bearer token
    And an expense of 3123.86 PLN on "mKonto" dated 2026-11-07
    And an income of 3123.86 PLN on "Savings" dated 2026-11-09
    When I GET /api/v1/transfer-pairs/suggestions from 2026-11-01 to 2026-11-30
    Then the response holds one pair of 3123.86 PLN, the mKonto row outgoing and the Savings row incoming
    When I POST both ids to /api/v1/transfer-pairs, in either order
    Then the response is 200 and both rows are type transfer, without a category, linked to each other
    And repeating the POST returns 200 and changes nothing
    And a pair across currencies is refused with 422, a leg linked elsewhere with 409, an unknown id with 404
    When I POST a suggested pair to /api/v1/transfer-pairs/dismiss
    Then that pair is not suggested again
    And a suggestion request without dates, or spanning more than 800 days, is refused with 422
    And a PUT that sets linked_transaction_id is checked the same way and writes both legs

  KAL-API-010 @automated
  Scenario: Manage a subscription through the API
    Given a valid API bearer token, the Subscriptions category tree and a payee "Amazon"
    When I POST a subscription "Amazon Prime" for 49.00 every 365 days under the Subscriptions child "Streaming"
    Then the response is 201 with status "active"
    And GET /api/v1/subscriptions/{id} returns it
    When I PUT notes "plan roczny", amount 59.00 and cadence_days 30
    Then those three fields change and the name stays "Amazon Prime"
    When I POST /cancel without a date
    Then its status is "cancelled", and GET /api/v1/subscriptions?status=cancelled lists it
    When I POST /cancel with effective_on in the future on another subscription
    Then that one stays "active" with cancelled_at set to that date
    When I POST /reactivate
    Then its status is "active" and cancelled_at is empty
    When I DELETE it
    Then the response is 204 and a GET is 404
    And a category outside the Subscriptions tree, or a payee that does not exist, is 422 on create and update
    And GET, PUT, DELETE, cancel and reactivate of an unknown id are 404
    And the OpenAPI schema gives every subscription operation a summary

  KAL-API-012 @automated
  Scenario: Manage a standing order through the API
    Given a valid API bearer token and the accounts "mKonto" and "Oszczędności"
    When I POST a planned transfer "Przelew na oszczędności" of 2049.07 monthly from 2026-01-10 on "mKonto" with target_account_id "Oszczędności"
    Then the response is 201, active, with that target_account_id
    And GET /api/v1/planned-transactions/{id} returns it
    When I GET its occurrences from 2026-01-01 to 2026-03-31
    Then they are 2026-01-10, 2026-02-10 and 2026-03-10, each of 2049.07
    When I PUT amount 5378.00
    Then the amount is 5378.00, the name is unchanged, and the next occurrences are of 5378.00
    When I POST /toggle-active
    Then is_active is false, and GET /api/v1/planned-transactions?active=false lists it while ?active=true does not
    When I DELETE it
    Then the response is 204 and a GET is 404
    And an account, target account, category or payee that does not exist is 422 on create
    And a PUT that sets a required field to null is 422 and changes nothing
    And an occurrences window whose end is before its start, or that spans more than 366 days, is 422
    And GET, PUT, DELETE, toggle-active and occurrences of an unknown id are 404

  KAL-API-013 @automated
  Scenario: Run a savings goal end to end through the API
    Given a valid API bearer token
    And accounts "PKO Main" holding 1000.00 PLN, "Konto wakacyjne" holding 0.00 PLN and "Konto EUR" holding 0.00 EUR
    When I POST a fund "Wakacje 2030" of kind vacation with target 6000.00 by 2030-06-01 backed by "Konto wakacyjne" to /api/v1/reserve-funds
    Then the response is 201 with is_archived false
    And GET /api/v1/reserve-funds/{id} shows current_balance 0.00 and progress_pct 0.00
    When I POST a contribution of 500.00 from "PKO Main" dated 2026-11-15 to /api/v1/reserve-funds/{id}/contribute
    Then the response is 200 with current_balance 500.00 and progress_pct 0.08
    And "PKO Main" holds 500.00
    When I PUT name "Wakacje w Grecji 2030" and target_amount 5000.00
    Then the response has that name and target 5000.00, and GET shows progress_pct 0.10
    And a contribution from "Konto EUR" is 422, one from "Konto wakacyjne" to itself is 422
    And a contribution to an emergency fund "Poduszka" is 422
    When I POST /api/v1/reserve-funds/{id}/close releasing to "PKO Main" dated 2026-11-20
    Then the response is 200 with is_archived true
    And "PKO Main" holds 1000.00 and "Konto wakacyjne" holds 0.00
    And GET /api/v1/reserve-funds omits the goal, but include_archived=true lists it
    And a further contribution is 422
    When I POST /api/v1/reserve-funds/{id}/unarchive
    Then is_archived is false and archived_at is null
    When I DELETE /api/v1/reserve-funds/{id}
    Then the response is 204 and GET /api/v1/reserve-funds/{id} is 404
    And a fund backed by account id 999999 is refused with 422
    And a PUT that sets name to null, or a target_date on an emergency fund, is 422

  KAL-API-014 @automated
  Scenario: Bulk transaction operations through the API
    Given a valid API bearer token
    And PLN accounts "mKonto" and "Savings", and an EUR account "Revolut EUR"
    And expense categories "Spożywcze" and "Transport", and an income category "Wynagrodzenie"
    When I POST to /api/v1/transactions/bulk an expense of 45.99 on "mKonto" dated 2026-11-03 described "LIDL WARSZAWA" and an expense of 120.00 on "mKonto" dated 2026-11-04 described "ORLEN", both in "Spożywcze"
    Then the response is 201 with created_count 2 and two ids
    And a bulk request with a row on an account that does not exist is 422 and stores none of its rows
    And a bulk row carrying splits, tag_ids or type transfer is 422
    When I POST both ids and "Transport" to /api/v1/transactions/bulk/category
    Then the response is 200 with updated_count 2 and both rows are in "Transport"
    And the same request with "Wynagrodzenie" is 422 and neither row changes
    And the same request with one id that does not exist is 404 and neither row changes
    And more rows or ids than KALETA_API_BULK_MAX_ITEMS is 413
    When I POST a transfer of 500.00 from "mKonto" to "Savings" dated 2026-11-05 described "Na oszczędności" to /api/v1/transactions/transfers
    Then the response is 201 with an outgoing leg on "mKonto" and an incoming leg on "Savings", both 500.00, type transfer, internal, linked to each other
    And a transfer from "mKonto" to "mKonto" is 422, and one to an account that does not exist is 404
    And a transfer from "mKonto" to "Revolut EUR" without an exchange_rate is 422
    And a transfer of 460.00 from "mKonto" to "Revolut EUR" with exchange_rate 0.2350 stores an incoming leg of 108.10
    When I GET /api/v1/transactions/export
    Then the response is 200 text/csv with Content-Disposition attachment and a filename like "kaleta_ledger_2026-11-15.csv"
    And the first line is "date,type,amount,currency,account,category,payee,description,tags,is_internal_transfer"
    And a line is "2026-11-03,expense,45.99,PLN,mKonto,Transport,,LIDL WARSZAWA,,false"

  KAL-API-015 @automated
  Scenario: Manage tags and categorisation rules through the API
    Given a valid API bearer token
    And an account "mKonto" and the expense categories "Spożywcze" and "Alkohol"
    When I POST a tag named "Wakacje" with color "#2E7D32" to /api/v1/tags
    Then the response is 201 and GET /api/v1/tags lists "Wakacje"
    And a second tag named "Wakacje" is refused with 409
    And a tag named "   " is refused with 422
    And a tag "Urlop" with color "red" is refused with 422
    And each of these refusals names its field and the key of its translation
    And a tag sent with an empty color, icon or description is stored without them
    When I PUT the name "Urlop 2026" to that tag
    Then GET /api/v1/tags/{id} returns the name "Urlop 2026" and the color "#2E7D32"
    And a PUT with name null is refused with 422
    Given an expense of 54.30 PLN on "mKonto" dated 2026-11-14, described "Hotel Sopot" and tagged "Urlop 2026"
    When I DELETE the tag
    Then the response is 204, GET /api/v1/tags no longer lists it
    And the expense of 54.30 PLN still exists, without tags
    When I POST a categorisation rule with pattern "LIDL", category "Spożywcze" and priority 10 to /api/v1/categorisation-rules
    Then the response is 201 with category_name "Spożywcze", match_mode "contains" and is_active true
    And a rule for category id 999999 is refused with 404
    And a rule with pattern "   " is refused with 422
    When I PUT category "Alkohol" and is_active false to that rule
    Then the response has category_name "Alkohol" and is_active false
    And GET /api/v1/categorisation-rules?active_only=true does not list it
    And a PUT with is_active null is refused with 422
    When I DELETE the rule
    Then the response is 204 and a second DELETE is 404
    Given four expenses on "mKonto" described "LIDL WARSZAWA", without a payee, filed under "Spożywcze"
    When I POST description "LIDL WARSZAWA" and category "Spożywcze" to /api/v1/categorisation-rules/suggestions
    Then the response is 200 with pattern "LIDL WARSZAWA", category_name "Spożywcze" and match_count 4
    And GET /api/v1/categorisation-rules is still empty
    And with only three such expenses the response is null
    And GET /api/v1/import-rules is still empty

  KAL-API-016 @automated
  Scenario: Read spending, merchants, budget variance, YTD, YoY and safe-to-spend through the API
    Given a valid API bearer token and the account "mKonto" in PLN
    And the income category "Wynagrodzenie" and the expense categories "Czynsz", "Spożywcze" and "Paliwo"
    And budgets for March 2025 of 2000.00 for "Czynsz" and 800.00 for "Spożywcze"
    And these transactions on "mKonto":
      | date       | type    | amount  | category      | payee        |
      | 2024-03-10 | expense |  900.00 | Spożywcze     | Lidl         |
      | 2025-02-20 | expense |  150.00 | Paliwo        | Orlen        |
      | 2025-03-01 | income  | 6000.00 | Wynagrodzenie | ACME         |
      | 2025-03-03 | expense | 2000.00 | Czynsz        | Spółdzielnia |
      | 2025-03-05 | expense |  450.00 | Spożywcze     | Lidl         |
      | 2025-03-12 | expense |  520.00 | Spożywcze     | Biedronka    |
      | 2025-03-14 | expense |  300.00 | Paliwo        | Orlen        |
      | 2025-03-18 | expense |  130.00 | Spożywcze     | Lidl         |
    When I GET /api/v1/reports/spending-by-category from 2025-03-01 to 2025-04-01
    Then the rows are "Czynsz" 2000.00, "Spożywcze" 1100.00 and "Paliwo" 300.00, in that order
    And the total is 3400.00 and the share of "Czynsz" rounds to 58.82
    When I GET /api/v1/reports/top-merchants from 2025-03-01 to 2025-04-01
    Then the merchants are "Spółdzielnia" 2000.00 (1), "Lidl" 580.00 (2), "Biedronka" 520.00 (1) and "Orlen" 300.00 (1), in that order
    And with limit 2 only "Spółdzielnia" and "Lidl" are returned
    When I GET /api/v1/reports/budget-variance for 2025-03
    Then the rows are "Czynsz", "Spożywcze" and "Paliwo", in that order
    And "Czynsz" has planned 2000.00, actual 2000.00, variance 0 and is not over budget
    And "Spożywcze" has planned 800.00, actual 1100.00, variance -300.00, spent_pct 137.5 and is over budget
    And "Paliwo" has planned 0, actual 300.00, variance -300.00, no variance_pct and is not over budget
    And total_planned is 2800.00 and total_actual is 3400.00
    When I GET /api/v1/reports/ytd for 2025
    Then income is 6000.00, expenses 3550.00, net 2450.00 and the savings rate rounds to 40.83
    And the top expense categories are "Czynsz" 2000.00, "Spożywcze" 1100.00 and "Paliwo" 450.00
    When I GET /api/v1/reports/yoy for 2025 on the expense basis
    Then there are 12 rows; March is 3400.00 against 900.00 with delta 2500.00
    And February is 150.00 against 0 with no delta_pct
    And the totals are 3550.00 this year, 900.00 last year and a delta of 2650.00
    When I GET /api/v1/reports/safe-to-spend as of 2025-03-20
    Then income is 6000.00, spent 3400.00, committed 0.00 and free 2600.00
    And days_left is 12, per_day 216.67, trailing_avg_per_day 118.33 and it is spendable
    And a period with no transactions returns 200 with empty rows and zero totals
    And a range whose end is not after its start, or that spans more than 366 days, is refused with 422
    And basis "transfer" on /yoy is refused with 422

  KAL-API-017 @automated
  Scenario: Check budget realization and carry a month forward through the API
    Given a valid API bearer token
    And expense categories "Czynsz", "Jedzenie", "Rozrywka" and "Prezenty"
    And April 2026 budgets of 2000.00 for "Czynsz", 1200.00 for "Jedzenie" and 300.00 for "Rozrywka"
    And a March 2026 budget of 1000.00 for "Jedzenie"
    And April 2026 expenses of 2000.00 "Czynsz" on 2026-04-01, 450.00 "Jedzenie" on 2026-04-05, 360.00 "Rozrywka" on 2026-04-10, 150.00 "Jedzenie" on 2026-04-12 and 190.00 "Prezenty" on 2026-04-14
    And expenses of 700.00 "Jedzenie" on 2026-03-10 and 999.00 "Jedzenie" on 2026-05-02
    When I GET /api/v1/budgets/realization?year=2026&month=4&as_of=2026-04-15
    Then the response is 200 with the categories in the order "Prezenty", "Rozrywka", "Czynsz", "Jedzenie"
    And "Prezenty" is over with planned 0.00, actual 190.00 and used_pct null
    And "Rozrywka" is over with planned 300.00, actual 360.00, remaining -60.00 and used_pct 120.0
    And "Czynsz" is warning with actual 2000.00 and used_pct 100.0
    And "Jedzenie" is on_track with actual 600.00, remaining 600.00 and used_pct 50.0
    And every row has elapsed_pct 50.0
    And the totals are planned 3500.00, actual 3150.00, remaining 350.00, used_pct 90.0, over 2 and rows 4
    When I GET /api/v1/budgets/summary?start=2026-03-01&end=2026-04-30
    Then the categories are "Czynsz" 2000.00 spent of 2000.00, "Jedzenie" 1300.00 of 2200.00, "Prezenty" 190.00 of 0.00 and "Rozrywka" 360.00 of 300.00
    And the totals are budget 4500.00, actual 3850.00 and remaining 650.00
    Given a May 2026 budget of 250.00 for "Rozrywka"
    When I POST /api/v1/budgets/copy-forward from 2026-04 to 2026-05
    Then the response is 200 with written 2
    And May 2026 holds "Czynsz" 2000.00, "Jedzenie" 1200.00 and "Rozrywka" 250.00
    When I POST the same copy with overwrite true
    Then the response is 200 with written 3 and May 2026 "Rozrywka" is 300.00
    When I POST /api/v1/budgets/bulk with June 2026 entries "Czynsz" 2000.00 and "Jedzenie" 1100.00
    Then the response is 200 with written 2 and June 2026 holds exactly those two budgets
    And a bulk request with an unknown category_id is 422 and writes nothing
    And a copy whose source and target month are the same is 422
    And a summary whose end is before its start is 422

  KAL-API-018 @automated
  Scenario: Track money lent to a person through the API
    Given a valid API bearer token
    And an account "mKonto" holding an income of 250.00 PLN dated 2026-11-10
    When I POST the counterparty "Marek Nowak" to /api/v1/personal-loans/counterparties
    Then the response is 201
    And POSTing "Marek Nowak" again is refused with 409
    When I POST a loan of 400.00 PLN, direction outgoing, to "Marek Nowak" opened on 2026-11-01
    Then the response is 201 with status outstanding and remaining 400.00
    When I POST a 250.00 repayment dated 2026-11-10 linked to the 250.00 income on "mKonto"
    Then GET of the loan shows repaid_total 250.00, remaining 150.00, status outstanding
    And linking that same income to a second repayment is refused with 409
    When I POST a 200.00 repayment dated 2026-11-20 mirrored to account "mKonto"
    Then "mKonto" holds a 200.00 income "Personal loan repayment: Marek Nowak" dated 2026-11-20
    And the loan is settled with remaining -50.00 and a settled_at stamp
    When I POST a loan of 150.00 PLN, direction incoming, from "Anna Kowalska" opened on 2026-11-05
    Then GET /api/v1/personal-loans/totals shows they_owe_you 0.00, you_owe 150.00, outstanding_count 1, settled_count 1
    When I DELETE the 200.00 repayment
    Then the "Marek Nowak" loan is outstanding again with remaining 150.00 and no settled_at
    And the 200.00 income stays on "mKonto"
    When I PUT status settled on the "Anna Kowalska" loan
    Then it is settled with a settled_at stamp
    And a loan naming an unknown counterparty is refused with 422
    And a repayment giving both link_transaction_id and link_account_id is refused with 422
    And a repayment mirrored to an unknown account is refused with 422
    And deleting a repayment through another loan's URL is 404
    When I DELETE the "Marek Nowak" loan
    Then the response is 204, its repayments are gone and the 250.00 and 200.00 incomes stay on "mKonto"

  KAL-API-019 @automated
  Scenario: Read an account's balance forecast through the API
    Given a valid API bearer token
    And an account "PKO Main" with income and expense rows on 20 distinct days in the last 60 days
    When I GET /api/v1/forecast/balance?account_id={PKO Main}&horizon_days=30
    Then the response is 200 with account_name "PKO Main" and insufficient_data false
    And it holds exactly 30 points with is_forecast true, after the history points
    And the point dates strictly increase, and every forecast point has lower <= value <= upper
    And value, lower and upper are decimal strings with two places
    And forecaster_model is "prophet" or "naive", and kpis gives the predicted balance on the last point's date
    When I GET it with preset=conservative
    Then no forecast value is above the baseline's value on the same date
    When the account has rows on only 5 distinct days
    Then the response is 200 with insufficient_data true, no points and kpis null
    And an unknown account_id is 404
    And horizon_days 0 or 721 is 422
    And a request without credentials is 401

  KAL-API-020 @automated
  Scenario: Read investment totals per currency through the API
    Given a valid API bearer token
    And a holding "V80A" in PLN of 10 units bought at 420.00 and priced at 450.00, all dated today
    And a holding "VWCE" in EUR of 2 units bought at 100.00 today
    And a holding "OLD1" in PLN of 1 unit bought at 50.00 today, then archived
    When I GET /api/v1/holdings/totals
    Then the response is 200 with two rows, "EUR" first, then "PLN"
    And the EUR row reads value 200.00, cost_basis 200.00, gain 0.00
    And the PLN row reads value 4500.00, cost_basis 4200.00, gain 300.00
    And without credentials the response is 401

  KAL-API-021 @automated
  Scenario: List the ledger rows that can pay for a purchase
    Given a valid API bearer token
    And on one PLN account with an expense category: a 420.00 expense,
      a 300.00 expense linked to a purchase of "V80A", and a 50.00 income
    And a 1000.00 transfer from that account to another of my accounts, made through /api/v1/transactions/transfers
    When I GET /api/v1/holdings/contribution-candidates
    Then the response is 200 and lists the 420.00 expense only, with its account's name and currency "PLN"
    And a limit of 0 or 201 is 422

  KAL-API-022 @automated
  Scenario: Correct and delete a holding's price through the API
    Given a valid API bearer token
    And a holding "V80A" of 10 units bought at 420.00 today
    And its price set to 450.00 yesterday and to 460.00 today
    When I PATCH the 460.00 price to 440.00
    Then GET /api/v1/holdings/{id} reads value 4400.00
    When I DELETE both prices
    Then the response is 204 each time and the holding's value reads 4200.00
    And an unknown price id is 404 for PATCH and DELETE
    And a PATCH without unit_price is 422
```

## Feature: Browser sessions write through the API

```gherkin
Feature: A page writes through the API with its session
  As a member who works in the browser
  I want Kaleta's own pages to save my changes with the session I signed in with
  So that no page holds an API token, and no other site can write for me

  KAL-SPA-001 @automated
  Scenario: A same-origin write with the token succeeds
    Given I am signed in and my data is unlocked
    And the page read its CSRF token from "/api/v1/session"
    When the page POSTs an account with the token in "X-Kaleta-CSRF"
    Then the response status is 201 and the account is saved
    And PUT, PATCH and DELETE work the same way

  KAL-SPA-002 @automated
  Scenario: A write without the session's own token is refused
    Given I am signed in and my data is unlocked
    When a write comes with no token, a wrong one, another session's,
      or one from before I signed in again
    Then the response status is 403 and the error code is "csrf_failed"
    And nothing is saved

  KAL-SPA-003 @automated
  Scenario: A cross-site write is refused even with a valid cookie and token
    Given I am signed in and my data is unlocked
    When a write with my valid token comes from a page of another origin
    Then the response status is 403 and the error code is "cross_origin"
    And nothing is saved

  KAL-SPA-004 @automated
  Scenario: An expired or revoked session cannot write
    Given the page read its CSRF token while I was signed in
    When my session has expired or was signed out everywhere
    And the page sends a write with that token
    Then the response status is 401 and nothing is saved

  KAL-SPA-011 @automated
  Scenario: A locked family cannot write, and the session says it is locked
    Given I am signed in and my data is locked
    When the page reads "/api/v1/session"
    Then the response status is 200 with "locked" true and my language
    When the page sends a write with a valid token
    Then the response status is 423 and nothing is saved

  KAL-SPA-012 @automated
  Scenario: A member who must change their password cannot write
    Given I signed in with a password the administrator set
    When a write with a valid token comes before I choose my own password
    Then the response status is 401 and nothing is saved

  KAL-SPA-013 @automated
  Scenario: A session of a family that is not active is refused
    Given I am signed in
    When my family is suspended, being re-keyed, being deleted or gone
    Then my session's reads and writes are answered with 401
    And nothing is saved

  KAL-SPA-014 @automated
  Scenario: A refused write does not keep the session alive
    Given I was last active 11 hours ago and the idle limit is 12 hours
    When a write is refused for its origin, its token or a locked family
    Then my last activity is still 11 hours ago
    But a write that is accepted counts as activity
```

---

## Feature: Build version

Every build carries a version derived from git, so a running instance —
its health probe, debug panel, logs, bug reports and events — can be traced
back to the exact commit it was built from, instead of a frozen `0.1.0`.

```gherkin
Feature: Build version
  As an operator
  I want every build to report a real, git-derived version
  So that I can tell which commit a running instance is

  KAL-OPS-001 @automated
  Scenario: The app reports a git-derived, commit-traceable version
    Given a build of the app
    Then its version is not the hard-coded "0.1.0"
    And its version has a PEP 440 shape (a release, or X.Y.devN+g<sha> between tags)
    And the version from the package, from kaleta.__version__ and from an authenticated /api/v1/health agree (version is family tier and up, KAL-SEC-001)
    And the version fits the String(40) column that events and bug reports store it in
```

## Feature: Navigation

```gherkin
Feature: Workflow-based navigation
  As the Kaleta owner
  I want the sidebar organised by when I use each page
  So that daily work is at hand and setup pages stay out of the way

  KAL-NAV-001 @automated
  Scenario: Sidebar shows pinned entries and workflow groups
    Given I am signed in on a narrow viewport
    When I open the sidebar from the tab bar's More
    Then the sidebar shows Dashboard and Financial Wizard pinned at the top
    And below them the groups Capture, Monthly cycle, Plans & funds, Insight, and Setup

  KAL-NAV-002 @automated
  Scenario: Setup group is collapsed by default
    Given I am signed in with no stored sidebar preferences
    When I open the sidebar on a narrow viewport
    Then the Setup group header is visible
    And the items inside Setup are hidden until I click the group header

  KAL-NAV-003 @planned
  Scenario: Collapse state persists across reloads
    Given I expanded the Setup group
    When I reload the page
    Then the Setup group is still expanded

  KAL-NAV-004 @automated
  Scenario: Every sidebar entry routes to its page
    Given I am signed in on a narrow viewport
    When I click each sidebar entry in turn
    Then each click navigates to the entry's page URL

  KAL-NAV-005 @automated
  Scenario: Wizard sub-pages are reachable from the sidebar
    Given I am signed in on a narrow viewport
    When I click Subscriptions, Monthly Readiness, Safety Funds, or Personal Loans in the sidebar
    Then I land on the corresponding page under /wizard/ without visiting the Wizard hub first

  KAL-NAV-006 @automated
  Scenario: A bottom tab bar replaces the drawer on a narrow viewport
    Given I am signed in
    When I open the dashboard on a 390 pixel wide viewport
    Then a bar fixed to the foot of the screen shows Home, Ledger, Add, Plan and More
    And every tab is at least 44 pixels tall
    And the sidebar is not covering the page
    And tapping More opens the sidebar over it
    And tapping Add opens the new-transaction form
    And the header offers one way into the palette, not the wide bar's as well
    And a 900 pixel window navigates from the top bar and shows no tab bar

  KAL-NAV-007 @automated
  Scenario: The sidebar is docked on a wide viewport and remembers its width
    Given I am signed in
    When I open any page on a 1360 pixel wide viewport
    Then the sidebar stands beside the page, 236 pixels wide, without covering it
    And the entry for the page I am on is marked
    And the header reads the wordmark, a divider and the page's name
    And the browser tab carries the page's name too
    And there is no tab bar
    When I collapse the sidebar from the header
    Then it narrows to a 64 pixel rail of icons
    And it is still a rail after I load another page
    And Settings — Appearance offers the same expanded-or-collapsed choice

  KAL-NAV-009 @automated
  Scenario: The account avatar carries the account's own actions
    Given I am signed in
    When I open the menu behind the initials in the header
    Then it names the account I am signed in as
    And it offers to log out
    And it offers to close the database

  KAL-NAV-008 @automated
  Scenario: The command palette reaches any page by name
    Given I am signed in on a wide viewport
    When I press Ctrl+K and type part of a page's name
    Then only the pages matching what I typed are listed
    And pressing Enter opens the first of them
    And a name that matches nothing says so instead of listing everything
    And pressing Enter with nothing typed leaves me where I am
    And the shortcut works while a text field has the caret, where I most need it

  KAL-NAV-010 @automated
  Scenario: Sidebar entries are links
    Given I am signed in
    When I look at the sidebar on the Transactions page
    Then every entry is a link to its own page, so I can open it in a new tab
    And only the Transactions entry is marked as the current page

  KAL-NAV-011 @automated
  Scenario: A sidebar group opens and closes from the keyboard
    Given I am signed in and the Setup group is closed
    When I press Enter on the Setup header
    Then the group opens and I see Accounts
    When I press Space on the Setup header
    Then the group closes

  KAL-NAV-012 @automated
  Scenario: A palette row opens from the keyboard
    Given I have opened the command palette
    When I press Tab until a page's row is focused
    And I press Enter
    Then that page opens
```

## Feature: Dashboard Customization

```gherkin
Feature: Dashboard Customization
  As the Kaleta owner
  I want to reset the dashboard grid without losing the widgets I chose
  So that a messy layout and an unwanted widget are two separate problems

  KAL-DSH-001 @automated
  Scenario: Reset layout keeps the enabled set
    Given I have toggled off the "Net Worth Trend" widget
    And I have resized the "Cashflow" widget from 4x2 to 2x2
    When I open Customize and click "Reset layout"
    Then the "Cashflow" widget is back at 4x2 in its canonical position
    And the "Net Worth Trend" widget is still absent from the dashboard

  KAL-DSH-002 @automated
  Scenario: Reset widgets restores everything
    Given I have toggled off the "Net Worth Trend" widget
    And I have resized the "Cashflow" widget from 4x2 to 2x2
    When I open Customize and click "Reset widgets"
    Then every default widget is enabled again
    And each widget is back at its default size and canonical position

  KAL-DSH-003 @automated
  Scenario: Reset layout honours a toggle made in the same dialog
    Given every widget is enabled
    And I am in the Customize dialog
    When I untick "Net Worth Trend" and click "Reset layout" without saving
    Then the "Net Worth Trend" widget is absent from the dashboard

  KAL-DSH-004 @automated
  Scenario: Legacy KPI layout migrates to the merged cards
    Given my saved dashboard still lists the seven single-figure KPI widgets
    When the dashboard loads
    Then those seven are replaced by the "Total balance" and "This month" cards
    And each merged card takes the position of the first widget it replaced
    And the widgets I had placed after them keep their order
    And loading the dashboard again does not add a second copy

  KAL-DSH-005 @manual
  Scenario: The merged cards say what they leave out
    Given I have five accounts and income booked this month
    When I open the dashboard
    Then the "Total balance" card names my three largest accounts by size
    And one more tile reads "Other accounts (2)" carrying their combined balance
    And the tiles plus that one add up to the hero figure above them
    And the "This month" card fills its savings bar to the share of income I kept
    And a tick on that bar marks the 20% target
    And an eyebrow above the page title says which month and day these figures stand at
    And a budget-variance row past 110% of its plan reads in the expense colour,
      one below it in the warning colour

  KAL-DSH-006 @automated
  Scenario: Safe to spend is income minus what is committed minus what is spent
    Given it is the 10th of a 30-day month
    And 6000.00 of income has posted this month
    And 1500.00 of expenses have posted this month
    And a planned rent of 2200.00 falls on the 28th and has not been posted
    When the dashboard works out what is safe to spend
    Then the free figure reads 2300.00
    And 21 days are left to spread it over
    And the per-day figure reads 109.52

  KAL-DSH-007 @automated
  Scenario: The phone dashboard opens on the answer, then stacks into bands
    Given I am signed in
    When I open the dashboard on a 390 pixel wide viewport
    Then there is no page title above the first widget
    And the safe-to-spend hero is the first thing on the page
    And the hero's eyebrow reads "Safe to spend" and how many days are left
    And the per-day sentence sits above the split bar, not below it
    And the first band carries no heading of its own
    And the widgets below it are stacked in bands headed This month, Watch and Latest
    And the hero is there even though Customize shows it unticked, because the
      tick is about the desktop grid and the phone leads with it either way
    And the hero stands on the ground, with no card around it
    And "Needs attention" is a paper card of 44-pixel rows, each with a bullet
      and a chevron, instead of the full-width accent banner
    And the month figures stand on the ground at 18 pixels of mono over a
      120-pixel chart, with no card around either and no pace bar, because the
      Watch band below already says the savings rate and the 30-day balance
    And Latest is a list of 52-pixel rows — payee over "03.07 · Żywność" with
      the amount to the right — instead of the five-column table
    And that list carries no "View all" link, because the band's own heading is
      its title and the Ledger tab is under the same thumb
    And the Watch band carries net worth, the six-month average savings rate,
      the 30-day balance and the safety-fund cover as plain figures
    And the Watch band carries no widget cards at all
    And there is no widget grid and no Edit layout button
    And the page does not scroll sideways
    And a category name too long for a Latest row is cut short with an
      ellipsis instead of widening the page
    And a 1360 pixel window still gets the widget grid and no tab bar

  KAL-DSH-008 @automated
  Scenario: The desktop dashboard is one grid, and all of it drags
    Given I am signed in on a 1360 pixel wide viewport
    When I open the dashboard
    Then every widget I have enabled is inside one grid
    And there are no bands
    And the page leads with the Total balance and This month cards side by side,
      then the full-width "Needs attention" banner
    And the title row carries Edit layout beside Customize
    And clicking Edit layout unlocks dragging for the whole grid
    And the safe-to-spend hero is not there, because it is the phone's answer
      and Customize is what adds it
    And "Needs attention" is still the accent banner and Latest is still the
      five-column table: the width selects a rendering, it does not replace one

  KAL-DSH-009 @automated
  Scenario: The recent-transactions card dates its rows without the year
    Given I am signed in on a 1360 pixel wide viewport
    When I open the dashboard
    Then each row in the recent-transactions card reads its date as month-day
    And the year is dropped on purpose, so ten rows either side of a new year
      would read alike
    And "View all" opens the ledger, where the full date is

  KAL-DSH-010 @automated
  Scenario: A long account name is clipped to its tile, not spilled past the card
    Given I am signed in on a 1360 pixel wide viewport
    And three of my accounts have long names and the largest balances
    When I open the dashboard
    Then each of the three names fills one tile under the balance hero
    And a name too long for its tile is cut with an ellipsis, not rendered at
      its full width
    And no name reaches past the card's right edge
    And the full name is still available as the tile's tooltip

  KAL-DSH-011 @automated
  Scenario: The recent-transactions card signs a transfer leg like the ledger
    Given a transfer of 500.00 from "mBank" to "PKO BP" among my recent transactions
    When I open the dashboard on a wide viewport
    Then the outgoing leg on "mBank" reads -500.00 in the recent-transactions card
    And the incoming leg on "PKO BP" reads +500.00 in the recent-transactions card
    And the card agrees with the ledger, where each leg is signed by its
      direction (KAL-TRF-005) rather than by its type alone

  KAL-DSH-012 @automated
  Scenario: A desktop "Needs attention" banner item is reachable and activated by the keyboard
    Given a subscription past its expected renewal is among my wizard items
    When I open the dashboard on a 1360 pixel wide viewport
    Then that "Needs attention" banner item carries role "button" and is in the tab order
    And pressing Enter on it opens the same focused page a click opens
    And Space opens it too, because the row promises both keys a button does

  KAL-DSH-015 @automated
  Scenario: An overpaid credit card counts as an asset for that month
    Given a credit card that ended March overpaid by 25.00 PLN
    When I open Net Worth
    Then March's liabilities are 0.00
    And March's assets include the 25.00
    And net worth for March is unchanged

  KAL-DSH-013 @automated
  Scenario: A slow widget does not hold up the others
    Given every widget's data takes three seconds to answer
    When I open the dashboard
    Then every widget of my layout is on the page before any of them has its data
    And on a phone the Watch band's figures wait while the bands around them do not

  KAL-DSH-016 @automated
  Scenario: The layout follows me to another browser
    Given I moved and resized widgets on my laptop
    When I sign in on my phone
    Then the dashboard there has the same widgets, order and sizes
    And a member of another family still has the default dashboard

  KAL-DSH-017 @automated
  Scenario: A layout saved before the move to the SPA is still there after it
    Given my browsers kept dashboard layouts and dismissed suggestions of their own
    When Kaleta starts
    Then my newest layout is mine in every browser
    And every suggestion I dismissed in any of them stays dismissed
    And a browser that was signed out, or a member who is gone, is skipped
    And the files are left as they were, and a second start changes nothing

  KAL-DSH-018 @automated
  Scenario: A dismissed suggestion stays dismissed on another browser
    Given I dismissed "Plan next month" on my laptop
    When I open the Financial Wizard on my phone
    Then the next suggestion is shown there
    And the dashboard's "Needs attention" leaves the dismissed one out

  KAL-DSH-019 @automated
  Scenario: A widget moves by dragging and from the keyboard, and keeps its place
    Given I am signed in on a 1360 pixel wide viewport
    When I turn Edit layout on and drag the Total balance card down the grid
    Then the grid shows the new order, and it is there after a reload
    When I focus a widget and press Alt+ArrowDown
    Then it moves one place, and Alt+ArrowUp moves it back

  KAL-DSH-020 @automated
  Scenario: The total balance card counts what was booked today
    Given an account that opened at 9,000,000.00
    When I book 4,000.00 of income and 1,500.00 of spending on it today
    Then the "Total balance" hero is 2,500.00 higher than before
    And the account's tile reads 9,002,500.00

  KAL-DSH-021 @automated
  Scenario: The month card adds this month's income and spending
    When I book 4,000.00 of income and 1,500.00 of spending today
    Then the "This month" card's In is 4,000.00 higher than before
    And its Out is 1,500.00 higher
    And its Net is 2,500.00 higher
    And its savings bar marks a target of 20%

  KAL-DSH-022 @automated
  Scenario: The year-to-date card adds them too
    When I book 4,000.00 of income and 1,500.00 of spending today
    Then the "Year-to-Date" card's income is 4,000.00 higher than before
    And its expenses are 1,500.00 higher
    And its net is 2,500.00 higher

  KAL-DSH-023 @automated
  Scenario: The phone hero frees what came in less what went out
    Given I open the dashboard on a 390 pixel wide viewport
    When I book 4,000.00 of income and 1,500.00 of spending today
    Then the safe-to-spend hero is 2,500.00 higher than before
    And its bar names what is committed

  KAL-DSH-024 @automated
  Scenario: The trend cards draw their charts
    When I open the dashboard on a wide viewport
    Then the cashflow, savings-rate trend and net-worth trend cards each show
      their title over a chart
    And the net-worth trend covers twelve months, ending with this one

  KAL-DSH-025 @automated
  Scenario: The total balance card says what its tiles leave out
    Given accounts of 5,000.00, -4,000.00 on a credit card, 3,000.00, 100.00 and 50.00
    And 1,000.00 of the 5,000.00 came in today
    When the dashboard works out the total balance card
    Then the total reads 4,150.00
    And the tiles name the 5,000.00 account, the credit card and the 3,000.00 account,
      because a debt is as large as the same money saved
    And "Other accounts (2)" carries 150.00
    And the change over 30 days reads +1,000.00, 31.75% up

  KAL-DSH-026 @automated
  Scenario: The month card fills its savings bar to the share of income kept
    Given 5,000.00 of income and 4,000.00 of spending this month
    When the dashboard works out the month card
    Then the card keeps 20.0% of income and meets the 20% target
    And the bar is filled to 20%
    When 2,000.00 more is spent
    Then the card keeps -20.0% and its bar is empty, not drawn backwards

  KAL-DSH-027 @automated
  Scenario: The Watch band's savings rate averages the whole months that had income
    Given last month kept 20% of its income and the month before 50%
    And the month before that had spending and no income
    And this month has spent more than came in
    When the dashboard works out the Watch figures
    Then the six-month savings rate reads 35.0%
    And without any emergency fund the cover reads as no figure

  KAL-DSH-028 @automated
  Scenario: The 30-day balance is the forecast's, kept for the day
    Given 10.00 has come in every day for the last 20 days
    When the dashboard asks for the balance in 30 days
    Then it reads 500.00
    And a ledger too short to forecast gives no figure
    And a forecast made yesterday is not used today

  KAL-DSH-029 @automated
  Scenario: The safe-to-spend bar never draws less than nothing
    Given 6,000.00 came in this month and 1,500.00 was spent
    Then the bar is 25% spent and 75% free, with 4,500.00 free
    When 5,000.00 more is spent
    Then the bar is all spent and shows 0.00 free, while the hero says 500.00 over

  KAL-DSH-030 @automated
  Scenario: A due planned payment is posted from the dashboard
    Given a planned rent of 2345.67 falls today and has not been posted
    And a planned insurance of 321.00 falls in five days
    When I open the dashboard
    Then the Upcoming Planned card lists the rent at -2,345.67 with a Post button
    And it lists the insurance at -321.00 without one, because it is not due yet
    When I press Post beside the rent
    Then I am told that the rent is posted, and it leaves the card
    And the ledger holds the rent once, dated today, for 2345.67

  KAL-DSH-031 @automated
  Scenario: The activity cards show what was spent
    Given I paid one shop 97,531.24 yesterday and another one 96,420.13 today
    And my holiday category spent 277,951.37 this month against a plan of 200,000.00
    When I open the dashboard on a wide viewport
    Then Top merchants lists the first shop at 97,531.24, and not the second,
      because the card counts the 30 days up to yesterday
    And Budget variances lists the holiday category at +77,951.37,
      with 277,951.37 of 200,000.00 spent, 139%
    And Largest Expenses lists the purchase of 97,531.24 by its description,
      with its date and category under it
    And Quick Actions offers six pages, and each of them opens

  KAL-DSH-032 @automated
  Scenario: The phone's budgets card counts what went over
    Given eight categories have a plan this month and two of them spent past it
    When I open the dashboard on a 390 pixel wide viewport
    Then the budgets card is titled "Budgets, 2 of 8 over"
    And each of its rows is the category, its spend as a percentage of plan and a bar,
      without the amounts the wide card writes under it
```

## Feature: Wizard Action Items

```gherkin
Feature: Wizard Action Items
  As the Kaleta owner
  I want one dashboard widget listing what every wizard section needs from me
  So that I see overdue loans and pending reviews without visiting each page

  KAL-WAC-001 @manual
  Scenario: Nothing needs attention
    Given no wizard section has an open item
    When I open the dashboard
    Then the "Needs attention" widget shows "All clear — nothing needs attention."

  KAL-WAC-002 @automated
  Scenario: A subscription past its expected renewal is listed
    Given a subscription whose next expected charge was 2 days ago
    When I open the dashboard
    Then the "Needs attention" widget lists that subscription
    And clicking the row opens the subscriptions page focused on it

  KAL-WAC-003 @automated
  Scenario: Loan urgency drives severity
    Given a personal loan due in 3 days
    And a personal loan that was due 1 day ago
    When I open the dashboard
    Then the overdue loan shows a danger severity
    And the loan due in 3 days shows a warning severity

  KAL-WAC-004 @automated
  Scenario: Items are ranked by urgency
    Given an overdue loan, an underfunded safety fund, and a subscription to review
    When I open the dashboard
    Then the "Needs attention" widget lists danger, then warning, then info
    And inside one severity the newest item comes first

  KAL-WAC-005 @manual
  Scenario: The banner renders at both sizes
    Given the "Needs attention" banner is on the dashboard
    When I resize it between 4x1 and 4x2 in edit mode
    Then both sizes render the actions without clipping
    And each action still shows its severity

  KAL-WAC-006 @automated
  Scenario: The wizard says what needs attention and why
    Given a safety fund below target
    When I open the financial wizard from the dashboard banner
    Then I see "Needs attention" with that item
    And a sentence saying why
    And a link to the fund

  KAL-WAC-007 @automated
  Scenario: Many items of one kind are one row
    Given three subscription renewals are due
    When I open the financial wizard
    Then they show as one row with a count
    And the row expands to their names
```

## Feature: Reminders

```gherkin
Feature: Reminders across the wizard sections
  As a household member
  I want Kaleta to remind me when a loan is due, a month needs planning
  or my subscriptions need a review
  So that I act on time without visiting every wizard page

  Reminders are written by a daily job that runs with nobody signed in, so
  they hold no names or descriptions: only the kind, a date and an amount.

  KAL-NTF-001 @automated
  Scenario: A loan due in 7 days produces a reminder after the daily run
    Given reminders are turned on for the household
      And today is 2026-03-20
      And I lent 500.00 PLN to someone, due back on 2026-03-27
    When the daily run fires
    Then there is one "loan due soon" reminder for 500.00 PLN dated 2026-03-27
    When the daily run fires again the same day
    Then there is still exactly one

  KAL-NTF-002 @automated
  Scenario: The bell shows the reminder and leads to its page
    Given a "loan due soon" reminder is due
    When I open the dashboard
    Then the bell in the header shows 1
    When I open the bell's drawer
    Then it lists "A loan you gave is due soon"
    When I click "Open"
    Then I am on /wizard/personal-loans
      And the bell shows no count

  KAL-NTF-003 @automated
  Scenario: A reminder is e-mailed to the member
    Given the instance has a mail server configured
      And I turned on e-mail reminders
      And a "loan due soon" reminder for 500.00 PLN is due
    When the delivery runs
    Then one e-mail goes to my own address
      And its subject is "[Kaleta] A loan you gave is due soon"
    When the delivery runs again
    Then no second e-mail is sent

  KAL-NTF-004 @automated
  Scenario: A reminder is posted to a messenger webhook
    Given the instance allows members' own channels
      And my webhook is https://hooks.example.test/kaleta
      And a "loan due soon" reminder is due
    When the delivery runs
    Then the webhook receives JSON with "title", "body" and a "source_url"
      ending in /wizard/personal-loans

  KAL-NTF-005 @automated
  Scenario: A dismissed reminder stays gone
    Given a "loan due soon" reminder is due
    When I dismiss it
    Then the drawer no longer lists it
    When the daily run fires again within the reminder's window
    Then it is not written again

  KAL-NTF-006 @automated
  Scenario: Quiet hours hold delivery back until they end
    Given my quiet hours are 22:00 to 07:00
      And e-mail reminders are on and a reminder is due
    When the delivery runs at 23:00
    Then no e-mail is sent
    When the delivery runs at 08:00
    Then the e-mail is sent

  KAL-NTF-007 @automated
  Scenario: One failing producer does not stop the others
    Given a loan due within the reminder window and an active subscription
      at the start of a review period
      And the loan producer fails
    When the daily run fires
    Then the subscription review reminder is still written

  KAL-NTF-008 @automated
  Scenario: A webhook on a private address is refused
    Given the instance allows members' own channels
    When I save the webhook https://127.0.0.1/hook
    Then I see "Reminders can only be sent to a public address, not a private or local one."
    Given the instance does not allow members' own channels
    When I save any webhook
    Then I see "This instance does not allow your own mail server or a messenger webhook."

  KAL-NTF-009 @automated
  Scenario: A reminder holds no names
    Given I lent 500.00 PLN to "Jan Kowalski", due back in 7 days
    When the daily run fires with nobody signed in
    Then the reminder is written
      And neither the stored reminder nor its text contains "Jan Kowalski"

  KAL-NTF-010 @automated
  Scenario: Monthly planning and subscription review reminders
    Given today is 2026-03-27, 4 days before the month ends
      And April 2026 is not marked ready
    When the daily run fires
    Then a "plan next month" reminder for 2026-04-01 is written
    Given today is 2026-04-02 and I have one active subscription
      And reviews come every 3 months
    When the daily run fires
    Then a "subscription review" reminder for the period starting 2026-04-01 is written

  KAL-NTF-011 @automated
  Scenario: A settled loan's reminder disappears
    Given a "loan due soon" reminder is due
    When the loan is repaid in full
    Then the drawer no longer lists the reminder
      And it is not e-mailed

  KAL-NTF-012 @automated
  Scenario: Reminders are turned on in Settings
    Given reminders are off
    When I open Settings, the Notifications tab, turn reminders on and save
    Then I see "Notification settings saved"
      And the household's reminders are on

  KAL-NTF-013 @automated
  Scenario: Marking reminders read clears the count but keeps them
    Given two reminders are due
    When I mark one as read
    Then the bell shows 1 and the drawer still lists both
    When I choose "Mark all as read"
    Then the bell shows no count
      And the drawer still lists both

  KAL-NTF-014 @automated
  Scenario: A loan past its due date gets the overdue reminder
    Given reminders are turned on for the household
      And today is 2026-03-20
      And I lent 500.00 PLN, due back on 2026-03-19
    When the daily run fires
    Then there is one "loan overdue" reminder dated 2026-03-19
    Given the loan was due on 2026-03-12, 8 days ago
    When the daily run fires
    Then no reminder is written for it

  KAL-NTF-015 @automated
  Scenario: A member mutes one kind of reminder for themselves
    Given a "loan due soon" reminder is due
    When I turn off "Personal loan due soon" in my notification settings
    Then my drawer no longer lists it

  KAL-NTF-016 @automated
  Scenario: Old reminders are pruned after 90 days
    Given a reminder that showed on 2025-12-01 and one that showed on 2026-03-01
    When the daily run fires on 2026-03-20
    Then the one from 2025-12-01 is deleted
      And the one from 2026-03-01 is kept

  KAL-NTF-017 @automated
  Scenario: Planning reminders come only in the month's last days
    Given reminders are on and "plan next month" comes 5 days before the month ends
    When the daily run fires on 2026-03-26
    Then no "plan next month" reminder is written
    When the daily run fires on 2026-03-27
    Then the "plan next month" reminder for 2026-04-01 is written

  KAL-NTF-018 @automated
  Scenario: A member sends reminders through their own mail server
    Given the instance allows members' own channels
      And I saved my own SMTP server mail.example.test, sender me@example.test
      And e-mail reminders are on and a reminder is due
    When the delivery runs
    Then the e-mail goes through mail.example.test from me@example.test
      And not through the instance's mail server

  KAL-NTF-019 @automated
  Scenario: Turning the bell off hides reminders in the app
    Given a "loan due soon" reminder is due
    When I turn off "Bell in the app"
    Then my drawer lists nothing and the bell shows no count

  KAL-NTF-020 @automated
  Scenario: Quiet hours need both ends
    Given I have no quiet hours
    When I set quiet hours from 22:00 with no end and save
    Then I see "Set both ends of the quiet hours, or neither." at the end field
      And nothing of the form is saved
```

## Feature: Interaction feedback

```gherkin
Feature: Button press feedback
  As a user
  I want a button to react when I press it
  So that I can tell a click registered, even on flat or dense buttons

  KAL-UIX-001 @automated
  Scenario: A button dips while held and springs back on release
    There is no shared button factory (~394 ad-hoc buttons), so this is a
    single global rule: a composited transform, so it never shifts layout.

    Given I am on a page with an enabled button
    When I press and hold the button
    Then the button is nudged down while held
    When I release it
    Then the button returns to its resting position
```

```gherkin
Feature: Accessibility of the main pages
  As a person who uses a screen reader or needs readable contrast
  I want the main pages to meet the WCAG 2.1 A and AA rules a machine can check
  So that a change does not quietly lock me out

  KAL-UIX-002 @automated
  Scenario: The main pages pass an automated accessibility check
    The problems already known are listed in the test, each with the plan or
    chore that fixes it. The list can only shrink.

    Given a ledger with an account, a transaction, a budget and a planned payment
    When axe checks a main page at desktop width, and the dashboard and the ledger at phone width
    Then it reports no serious or critical problem that is not on the list
    And every problem on that page's list is still there

  KAL-UIX-003 @automated
  Scenario: A page says which language it is in
    Given my language is English
    When I open any page
    Then the page is marked as English
    When I choose Polish in Settings
    Then every page I open is marked as Polish

  KAL-UIX-004 @automated
  Scenario: A page has one main heading that names it
    When I open Transactions on a desktop or on a phone
    Then a screen reader finds exactly one level-1 heading, "Transactions"
    And the login page has exactly one level-1 heading too

  KAL-UIX-005 @automated
  Scenario: A dark page does not start light
    Given I use dark mode
    When I open a page and its scripts have not run yet
    Then the page background is already dark
    And the browser is told that the page is dark

  KAL-UIX-006 @automated
  Scenario: Enter saves the dialog I am typing in
    Given I am adding or editing a category, an account, an institution, a tag,
      a payee, a planned payment or a planned amount
    When I fill a field and press Enter
    Then the dialog closes and the value is saved once
    When I type an amount with more decimals than the field shows and press Enter
    Then it is saved rounded to the field's decimals
    When I open a drop-down in the dialog and press Enter on an option
    Then the option is chosen and the dialog stays open
    When I press Enter in a multi-line field
    Then it starts a new line and the dialog stays open

  KAL-UIX-007 @automated
  Scenario: An icon button says what it does
    Given a row with an Edit icon and a Delete icon
    When a screen reader reaches the two buttons
    Then it says "Edit" for one and "Delete" for the other

  KAL-UIX-008 @automated
  Scenario: The payment calendar works from the keyboard
    Given I am on the payment calendar
    When I reach "Next month" with Tab and press Enter
    Then the calendar shows the next month
    When I reach "Previous month" with Tab and press Enter
    Then the calendar shows this month again
    When I reach the 14th of next month with Tab
    Then it shows a 2px focus ring
    When I press Space
    Then the panel of the 14th opens beside the month
    And the focus is still on the 14th
    When I reach the panel's "Close" with Tab and press Enter
    Then the panel closes and the focus is back on the 14th

  KAL-UIX-009 @automated
  Scenario: A report card opens from the keyboard
    Given I am on Reports
    When I reach the "Income Statement" card with Tab
    Then it shows a 2px focus ring
    When I press Enter
    Then the Income Statement report opens

  KAL-UIX-010 @automated
  Scenario: A planned row opens its plan from the keyboard
    Given the ledger shows a planned payment due in 3 days
    When I reach its "Open the plan" button with Tab and press Enter
    Then the plan behind the row opens

  KAL-UIX-011 @automated
  Scenario: The report builder's rail works from the keyboard
    Given two saved reports, one grouped by weekday
    When I reach the "Account" field in the rail with Tab
    Then it shows a 2px focus ring
    When I press Enter
    Then the report is grouped by account
    And the focus is still on the "Account" field
    When I reach the "Month" field with Tab and press Space
    Then the report is grouped by month and the focus is still on "Month"
    When I reach the saved report's name with Tab and press Enter
    Then the saved report is loaded, grouped by weekday
    And the focus is still on its name
    When I reach its "Delete" with Tab and press Enter
    Then the report is gone and the focus is on another saved report
    When I delete the other saved report the same way
    Then the focus is on the rail's first field, or on another saved report if one is left
    Given a filter on one account
    When I reach "Clear this filter" with Tab and press Enter
    Then the report is filtered by no account

  KAL-UIX-012 @automated
  Scenario: A payee's pattern opens its editor from the keyboard
    Given the payee "Kiosk Klawiatura E2E" with its identities shown
    When I reach its pattern with Tab and press Enter
    Then the pattern's editor opens with "Kiosk Klawiatura E2E" in it

  KAL-UIX-013 @automated
  Scenario: A queued file is chosen from the keyboard
    Given two files in the import queue
    When I reach the name of the file not chosen yet with Tab and press Enter
    Then that file is the chosen one
    And the focus is still on its name

  KAL-UIX-014 @automated
  Scenario: A long subscription note expands from the keyboard
    Given a subscription whose note has two lines
    When I reach the note with Tab and press Enter
    Then the whole note shows and the note says it is expanded
    And the focus is still on the note
    When I press Enter again
    Then the note collapses

  KAL-UIX-015 @automated
  Scenario: The wizard's setup section opens and closes from the keyboard
    Given I am on the Financial Wizard
    When I reach the setup section's header with Tab and press Enter
    Then the section opens or closes, and the header says which
    And the focus is still on the header
```

---

## Feature: Installed app

```gherkin
Feature: Kaleta as an installed app
  As a person who opens Kaleta from my phone's home screen
  I want the app to keep none of my data in the browser and to say when it has no connection
  So that a shared device shows nothing of mine and I know why the app does not open

  KAL-PWA-001 @automated
  Scenario: Nothing of mine stays in the browser's app cache
    Given a browser where an earlier version had stored my dashboard page
    And I am signed in
    When I open the dashboard and then Transactions
    Then the only thing in the app cache is the offline page

  KAL-PWA-002 @automated
  Scenario: Without a connection the app says so
    Given I have opened Kaleta in this browser before
    When I open a page without a connection
    Then I read in English and in Polish that Kaleta cannot be reached
    When the connection is back and I choose "Try again"
    Then the dashboard opens
```

---

## Feature: Single-page app

```gherkin
Feature: The shell of the single-page app
  As a member who opens a screen that moved to the new frontend
  I want it to look and behave like the rest of Kaleta
  So that I do not notice which half of the app I am in

  KAL-SPA-005 @automated
  Scenario: A signed-out visitor returns to the ported path after signing in
    Given I am signed out
    When I open a ported path
    Then I am on the login page
    When I sign in
    Then I am on that path again

  KAL-SPA-006 @automated
  Scenario: The shell has my language and my theme
    Given I chose Polish and the dark mode in Kaleta
    When I open a ported path
    Then its navigation is in Polish
    And the page is dark

  KAL-SPA-007 @automated
  Scenario: A page of the single-page app runs no inline script and no eval
    Given I am signed in
    When I open a ported path
    Then its content security policy allows no inline scripts and no "eval"
    And the browser refuses both
    And the header, the navigation and every dialog of the shell work without them
    And a page that is not ported keeps the policy it had

  KAL-SPA-008 @automated
  Scenario: From a ported screen to one that is not, and back
    Given I am signed in and I opened "Tags", which is ported
    When I open "Settings", which is not, and then "Tags" again
    Then I did not have to sign in again
    And I can still add a tag

  KAL-SPA-015 @automated
  Scenario: Sign out from a ported screen
    Given I am signed in and I opened a ported screen
    When I choose "Log out" in the account menu
    Then the sign-out is recorded and I am on the login page
    And my unlock is forgotten, and its key share for this session as well
    And this browser has a new session id, and the old one opens nothing
    And another page cannot sign me out
    And it works while my data is locked

  KAL-SPA-016 @automated
  Scenario: Dark mode and the collapsed sidebar are kept from a ported screen
    Given I am signed in and I opened a ported screen
    When I turn on the dark mode and collapse the sidebar
    Then both are kept on the next page, ported or not
    And a value that is not true or false is refused
```

---

## Notes for test implementation

- Tests live in `tests/e2e/`
- Each feature file maps to one test module: `test_<feature>.py`
- Use `pytest-playwright` (sync API via `page` fixture)
- The app must be running on `http://localhost:8080` before the suite starts
- Each e2e app gets a database of its own on the suite's PostgreSQL (`fresh_database_url`)
- Fixtures in `tests/e2e/conftest.py` handle: starting the app with a test DB, seeding prerequisite data via the service layer, and cleanup
- Scenario steps translate directly to Playwright actions — no `pytest-bdd` required unless Gherkin step-binding is desired
