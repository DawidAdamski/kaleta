# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Security: the data passphrase, the browser sessions and API tokens.

Secrets come in request bodies and never go back out, with two exceptions that
are shown once: a new recovery code and a new API token. Their responses carry
``Cache-Control: no-store``.
"""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import CollapsedText

#: A bound on what the key derivation is handed; far above any passphrase a person types.
MAX_SECRET_LENGTH = 1024
#: ``api_tokens.label``.
MAX_TOKEN_LABEL_LENGTH = 100

#: Hidden in the model's repr and in a validation error's input, so a traceback or
#: a log line of the request cannot carry it.
Secret = Annotated[SecretStr, Field(max_length=MAX_SECRET_LENGTH)]


def _printable(value: str) -> str:
    """A label is shown in tables and written to the audit trail: no control characters."""
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise PydanticCustomError(
            "control_characters",
            "The text must not hold control characters",
            {"message_key": "errors.field.control_characters"},
        )
    return value


TokenLabel = Annotated[
    CollapsedText, Field(max_length=MAX_TOKEN_LABEL_LENGTH), AfterValidator(_printable)
]


class SessionKeysResponse(BaseModel):
    """Whether the data passphrase card shows, and what it says about recovery."""

    encryption: bool = Field(description="True when the instance encrypts the family's data")
    has_recovery: bool = Field(
        description="True when the member's key can also be opened with a recovery code"
    )


class PassphraseChange(BaseModel):
    """The current data passphrase and the new one.

    The confirmation of the new one is the page's business, as with every form
    that asks for a value twice.
    """

    model_config = ConfigDict(extra="forbid")

    current_passphrase: Secret
    new_passphrase: Secret


class RecoveryCodeRequest(BaseModel):
    """The data passphrase, which a new recovery code needs."""

    model_config = ConfigDict(extra="forbid")

    passphrase: Secret


class RecoveryCodeResponse(BaseModel):
    """A new recovery code. The old one no longer opens anything."""

    recovery_code: str = Field(description="Shown once: write it down or print it")


class ApiTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: TokenLabel


class ApiTokenResponse(BaseModel):
    """One of the member's API tokens. The token itself is never shown again."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    created_at: datetime
    last_used_at: datetime | None
    is_active: bool = Field(description="False once revoked")


class ApiTokenCreated(ApiTokenResponse):
    token: str = Field(description="Shown once: the server keeps only its hash")
