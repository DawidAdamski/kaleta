# SPDX-License-Identifier: AGPL-3.0-or-later
"""Investment holdings: a world ETF bought twice and a Polish savings bond (ADR-40).

Purchases are dated a few months back so the net-worth line shows the
holdings arriving, and the ETF has a recent price above what was paid.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.holding import Holding, HoldingPurchase, HoldingValuation, InstrumentKind
from kaleta.seeders.base import Seeder, row_count


def _months_ago(today: datetime.date, months: int) -> datetime.date:
    total = today.year * 12 + today.month - 1 - months
    return datetime.date(total // 12, total % 12 + 1, 1)


class InvestmentsSeeder(Seeder):
    key = "investments"
    icon = "trending_up"

    async def count(self, session: AsyncSession) -> int:
        return await row_count(session, Holding)

    async def create(self, session: AsyncSession) -> dict[str, int]:
        today = datetime.date.today()
        etf = Holding(
            name="ETF na rynki światowe",
            symbol="ETFSWIAT",
            kind=InstrumentKind.ETF,
            currency="PLN",
            note="Kupowane co kwartał w IKE",
            purchases=[
                HoldingPurchase(
                    purchased_on=_months_ago(today, 5),
                    units=Decimal("40"),
                    unit_price=Decimal("118.40"),
                ),
                HoldingPurchase(
                    purchased_on=_months_ago(today, 2),
                    units=Decimal("25"),
                    unit_price=Decimal("124.10"),
                ),
            ],
            valuations=[HoldingValuation(valued_on=today, unit_price=Decimal("129.85"))],
        )
        bond = Holding(
            name="Obligacje skarbowe 10-letnie",
            symbol="OBL10",
            kind=InstrumentKind.BOND,
            currency="PLN",
            note="",
            purchases=[
                HoldingPurchase(
                    purchased_on=_months_ago(today, 4),
                    units=Decimal("50"),
                    unit_price=Decimal("100.00"),
                )
            ],
        )
        session.add_all([etf, bond])
        return {"holdings": 2, "purchases": 3, "valuations": 1}

    async def remove(self, session: AsyncSession) -> None:
        await session.execute(delete(HoldingValuation))
        await session.execute(delete(HoldingPurchase))
        await session.execute(delete(Holding))
