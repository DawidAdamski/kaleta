# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any, Final, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.models.account import AccountType
from kaleta.schemas.fields import MoneyAmount

if TYPE_CHECKING:
    from kaleta.models.account import Account

__all__ = [
    "ACCOUNT_GROUP_KEY",
    "DEFAULT_ACCOUNT_CURRENCY",
    "OFFERED_CURRENCIES",
    "AccountActivityResponse",
    "AccountCreate",
    "AccountGrouping",
    "AccountOrder",
    "AccountResponse",
    "AccountType",
    "AccountUpdate",
]

DEFAULT_ACCOUNT_CURRENCY = "PLN"
#: What the account form and the settings offer. The API takes any three-letter code.
OFFERED_CURRENCIES: Final = (
    DEFAULT_ACCOUNT_CURRENCY,
    "EUR",
    "USD",
    "GBP",
    "CHF",
    "JPY",
    "CZK",
    "HUF",
    "NOK",
    "SEK",
    "DKK",
)

AccountGrouping = Literal["type", "institution"]
#: One group of the accounts page: a type, or an institution by its id.
ACCOUNT_GROUP_KEY = rf"^(type:({'|'.join(AccountType)})|institution:(none|[1-9][0-9]{{0,9}}))$"

#: An id the database can hold; a larger one would fail there instead of here.
_InstitutionId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class AccountOrder(enum.StrEnum):
    NAME = "name"
    #: No transactions first, then the oldest last transaction, then the name.
    ACTIVITY = "activity"


def _named(value: str | None) -> str | None:
    """A name that is sent must be one; leaving it out of an update is something else."""
    if not value:
        raise PydanticCustomError(
            "string_too_short", "An account needs a name", {"message_key": "accounts.name_required"}
        )
    return value


#: Constraints of the text itself. A ``max_length`` on "text or null" would count "items"
#: in its refusal, which has no translation.
_AccountName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class AccountCreate(BaseModel):
    name: Annotated[_AccountName, AfterValidator(_named)]
    type: AccountType = AccountType.CHECKING
    currency: str = Field(default=DEFAULT_ACCOUNT_CURRENCY, min_length=3, max_length=3)
    institution_id: _InstitutionId | None = None
    # The balance today. A new account has no transactions yet, so this is
    # also its opening balance.
    balance: MoneyAmount = Decimal("0.00")


class AccountUpdate(BaseModel):
    """What is left out stays. So does what is null, except the institution and the number."""

    name: Annotated[_AccountName | None, AfterValidator(_named)] = None
    type: AccountType | None = None
    # "Set the current balance to this": the service moves the opening
    # balance so that opening + ledger lands here. Transactions are untouched.
    balance: MoneyAmount | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    institution_id: _InstitutionId | None = None
    external_account_number: str | None = Field(default=None, max_length=50)


class AccountResponse(BaseModel):
    """An account with its derived current balance.

    ``balance`` is not a column: it is required here, with no default, so an
    ORM row validated without one fails loudly instead of reading as zero.
    Build it with :meth:`from_account`. No rules of the forms above: an old row
    stays readable.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: AccountType
    currency: str
    institution_id: int | None = None
    balance: Decimal
    external_account_number: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_account(cls, account: Account, balance: Decimal, **extra: Any) -> Self:
        fields = {
            name: getattr(account, name)
            for name in cls.model_fields
            if name != "balance" and name not in extra and hasattr(account, name)
        }
        return cls.model_validate({**fields, "balance": balance, **extra})


class AccountActivityResponse(AccountResponse):
    """Account plus coverage fields for import / accounts UI."""

    newest_transaction_date: date | None = Field(
        default=None, description="The date of the account's newest transaction"
    )
    last_import_at: datetime | None = None
    last_import_filename: str | None = None
    stale: bool = Field(
        default=False,
        description="No transaction, or none in the last 35 days: time for a new statement",
    )
