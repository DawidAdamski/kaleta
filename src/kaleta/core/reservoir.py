# SPDX-License-Identifier: AGPL-3.0-or-later
"""How full a reserve fund's reservoir is: the arithmetic behind the picture.

The funds page draws a fund as water standing in a basin. The shape encodes the
percentage; the *width* encodes the target relative to the largest target on the
page, so two equally full funds of very different size do not read as the same
thing. The page draws; this module says what to draw.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from decimal import Decimal

#: The narrowest reservoir, as a share of the widest one. Below this a small
#: fund's percentage label no longer fits inside it.
MIN_WIDTH_RATIO = Decimal("0.35")


class ReservoirState(enum.StrEnum):
    """What the reservoir shows. ``UNAVAILABLE`` is the degraded empty state."""

    UNAVAILABLE = "unavailable"
    EMPTY = "empty"
    PARTIAL = "partial"
    FULL = "full"
    OVERFLOW = "overflow"


@dataclass(frozen=True)
class ReservoirLevel:
    """How full a reservoir is.

    ``percent`` is rounded exactly as the bar layout rounds its label (the
    fraction quantized to 0.01, then ×100), so the two layouts never disagree
    about the same fund. ``fill`` is the drawn height, clamped to 0…1.
    """

    state: ReservoirState
    percent: int
    fill: Decimal

    @classmethod
    def of(cls, current: Decimal, target: Decimal, *, available: bool = True) -> ReservoirLevel:
        """Level for ``current`` against ``target``.

        A target of zero (or less) or a fund with no backing account has no
        meaningful level: it degrades to ``UNAVAILABLE`` with nothing drawn,
        never a division by zero.
        """
        if not available or target <= 0:
            return cls(ReservoirState.UNAVAILABLE, 0, Decimal("0"))
        fraction = (current / target).quantize(Decimal("0.01"))
        percent = round(float(fraction) * 100)
        if fraction <= 0:
            return cls(ReservoirState.EMPTY, percent, Decimal("0"))
        if fraction > 1:
            return cls(ReservoirState.OVERFLOW, percent, Decimal("1"))
        if fraction == 1:
            return cls(ReservoirState.FULL, percent, Decimal("1"))
        return cls(ReservoirState.PARTIAL, percent, fraction)


def width_ratio(target: Decimal, largest_target: Decimal) -> Decimal:
    """A reservoir's width as a share of the widest one on the page.

    Linear in the target, floored at :data:`MIN_WIDTH_RATIO` so the smallest
    fund stays legible. With no positive target anywhere every reservoir is
    full width.
    """
    if largest_target <= 0 or target >= largest_target:
        return Decimal("1")
    if target <= 0:
        return MIN_WIDTH_RATIO
    return max(MIN_WIDTH_RATIO, (target / largest_target).quantize(Decimal("0.0001")))
