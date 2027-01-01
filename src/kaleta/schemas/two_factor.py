# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response bodies of Settings' two-factor card."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, SecretStr

__all__ = [
    "MfaCodeBody",
    "MfaDisableBody",
    "MfaEnrolmentBody",
    "MfaEnrolmentResponse",
    "RecoveryCodesResponse",
]


def _stripped(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


#: A code from the authenticator app, or a recovery code where one is taken.
#: ``SecretStr``: a ``repr`` of the body, in a log or a traceback, shows stars.
#: Stripped first, so a blank code is refused here, before any prompt counts it.
Code = Annotated[SecretStr, BeforeValidator(_stripped), Field(min_length=1, max_length=64)]
#: The login password. Only its length is checked here; never echoed back.
Password = Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class MfaEnrolmentBody(BaseModel):
    """Start a setup. The password is asked only where the factor is hosted."""

    model_config = ConfigDict(extra="forbid")

    password: Password | None = Field(
        default=None,
        description="The login password; required when `GET /auth/mfa` says the factor is hosted",
    )


class MfaEnrolmentResponse(BaseModel):
    """The new factor's secret, shown once to be put into an authenticator app."""

    secret: str = Field(description="The key spelled out, for apps that cannot scan")
    uri: str = Field(description="The otpauth:// URI the QR code encodes")
    qr_svg: str = Field(description="The QR code of `uri`, as an SVG document")


class MfaCodeBody(BaseModel):
    """A code from the authenticator app."""

    model_config = ConfigDict(extra="forbid")

    code: Code


class MfaDisableBody(BaseModel):
    """Turning the factor off: the login password and a current or recovery code."""

    model_config = ConfigDict(extra="forbid")

    password: Password
    code: Code


class RecoveryCodesResponse(BaseModel):
    """Ten one-time recovery codes, shown once. Any set given earlier stops working."""

    codes: list[str]
