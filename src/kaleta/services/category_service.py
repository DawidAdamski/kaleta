# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import builtins
import zlib
from collections.abc import Iterable, Iterator

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.interfaces import LoaderOption

from kaleta.db.tenant_context import current_tenant
from kaleta.db.types import exact_index
from kaleta.exceptions import ConflictError, KaletaError, NotFoundError, ValidationError
from kaleta.models.category import Category, CategoryType
from kaleta.schemas.category import (
    CategoryCreate,
    CategoryOption,
    CategoryResponse,
    CategoryUpdate,
)
from kaleta.seeders.catalog import SUBSCRIPTION_CHILDREN as SUBSCRIPTION_PURPOSE_CHILDREN_PL
from kaleta.services.text_order import by_name

# Maximum category nesting depth supported by the UI (root → child).
_CATEGORY_TREE_DEPTH = 2


def _category_tree_load_options(depth: int = _CATEGORY_TREE_DEPTH) -> LoaderOption:
    """Eager-load nested ``children`` up to *depth* levels for safe DTO conversion."""
    loader = selectinload(Category.children)
    for _ in range(depth - 1):
        loader = loader.selectinload(Category.children)
    return loader


#: Billing-period children the Subscriptions tree once shipped
#: (``subscriptions-categories``), English and Polish default names — *only* the
#: ones with no purpose meaning. "Other"/"Inne" are deliberately absent: they are
#: the catch-all in both the old cadence tree and the new purpose tree, so an empty
#: one is kept, not retired. An unreferenced cadence child is retired when the
#: purpose children are ensured.
SUBSCRIPTION_CADENCE_CHILDREN: tuple[str, ...] = (
    "Monthly",
    "Yearly",
    "Miesięczne",
    "Roczne",
)

#: The Subscriptions tree's purpose children (``subscriptions-categories``), English —
#: the default this service ensures for a family. The Polish example data uses
#: ``seeders.catalog.SUBSCRIPTION_CHILDREN``.
SUBSCRIPTION_PURPOSE_CHILDREN: tuple[str, ...] = (
    "Streaming",
    "Music & audio",
    "Software & apps",
    "Phone & internet",
    "News & reading",
    "Fitness & health",
    "Cloud & backup",
    "Other",
)


async def lock_category_tree(session: AsyncSession) -> None:
    """Let nobody else change the family's category tree until ``session`` commits.

    What a rule of the tree reads (a parent, the subcategories, the names) is then still
    true when the change is written. The advisory lock is for writers that add a category,
    since a new row cannot be locked before it is there. The rows, lowest id first, are for
    ``CategoryMerge``, which locks those it merges in that order. ``key_share``: money may
    be booked on a category meanwhile, which is no change of the tree.
    """
    ctx = current_tenant()
    family_key = zlib.crc32((ctx.schema if ctx is not None else "public").encode()) & 0x7FFFFFFF
    # The second key is an account's id for an import, and those start at 1.
    await session.execute(select(func.pg_advisory_xact_lock(family_key, 0)))
    await session.execute(select(Category.id).order_by(Category.id).with_for_update(key_share=True))


class CategoryTree:
    """Categories as responses with their subcategories inside, from rows already read.

    Built from ``parent_id`` alone. The rules keep the tree at two levels, but older
    data may have a third, or a category that is its own parent; both can be read
    here, so that a member can see them and put them right.
    """

    def __init__(self, categories: Iterable[Category]) -> None:
        self._all = by_name(categories)
        self._under: dict[int, list[Category]] = {}
        for category in self._all:
            if category.parent_id is not None:
                self._under.setdefault(category.parent_id, []).append(category)

    def response(self, category: Category, above: frozenset[int] = frozenset()) -> CategoryResponse:
        """``category`` with everything under it; ``above`` is what it hangs from."""
        path = above | {category.id}
        return CategoryResponse(
            id=category.id,
            name=category.name,
            type=category.type,
            parent_id=category.parent_id,
            created_at=category.created_at,
            updated_at=category.updated_at,
            is_subscriptions_root=category.is_subscriptions_root,
            children=[
                self.response(child, path)
                for child in self._under.get(category.id, [])
                if child.id not in path
            ],
        )

    def flat(self) -> list[CategoryResponse]:
        """Every category, a subcategory both by itself and inside its parent."""
        return [self.response(category) for category in self._all]

    def roots(self) -> list[CategoryResponse]:
        """Each category once. One of a loop, which hangs from no root, stands as a root."""
        found = [self.response(c) for c in self._all if c.parent_id is None]
        shown = {category_id for root in found for category_id in self._ids(root)}
        for category in self._all:
            if category.id not in shown:
                root = self.response(category, frozenset(shown))
                found.append(root)
                shown.update(self._ids(root))
        return by_name(found)

    @classmethod
    def _ids(cls, response: CategoryResponse) -> Iterator[int]:
        yield response.id
        for child in response.children:
            yield from cls._ids(child)


class CategoryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self, type: CategoryType | None = None) -> builtins.list[Category]:
        """Return all categories (flat), children eagerly loaded."""
        stmt = select(Category).options(_category_tree_load_options())
        if type is not None:
            stmt = stmt.where(Category.type == type)
        result = await self.session.execute(stmt)
        return by_name(result.scalars().all())

    async def list_roots(self, type: CategoryType | None = None) -> builtins.list[Category]:
        """Return only top-level categories with children eagerly loaded."""
        stmt = (
            select(Category)
            .options(_category_tree_load_options())
            .where(Category.parent_id.is_(None))
        )
        if type is not None:
            stmt = stmt.where(Category.type == type)
        result = await self.session.execute(stmt)
        return by_name(result.scalars().all())

    async def list_tree(self, type: CategoryType | None = None) -> builtins.list[CategoryResponse]:
        """The root categories with their subcategories inside, each level by name."""
        roots = (await self._tree()).roots()
        return [root for root in roots if type is None or root.type == type]

    async def list_flat(self, type: CategoryType | None = None) -> builtins.list[CategoryResponse]:
        """Every category as a response: a subcategory by itself, and inside its parent."""
        categories = (await self._tree()).flat()
        return [c for c in categories if type is None or c.type == type]

    async def describe(self, category: Category) -> CategoryResponse:
        """One category as a response, with its subcategories inside."""
        return (await self._tree()).response(category)

    async def _tree(self) -> CategoryTree:
        return CategoryTree((await self.session.execute(select(Category))).scalars())

    async def _get_to_change(self, category_id: int) -> Category | None:
        """``get``, for a write: nobody else changes the tree until this session commits.

        A category of a loop comes out of it first, as a root. The page shows it as one,
        and SQLAlchemy can write no row that waits for itself.
        """
        await lock_category_tree(self.session)
        category = await self._read_again(category_id)
        if category is None or not await self._is_below(category_id, category_id):
            return category
        await self.session.execute(
            update(Category).where(Category.id == category_id).values(parent_id=None)
        )
        return await self._read_again(category_id)

    async def _read_again(self, category_id: int) -> Category | None:
        """``get`` past what this session remembers, which may be from before the lock."""
        result = await self.session.execute(
            select(Category)
            .options(_category_tree_load_options())
            .execution_options(populate_existing=True)
        )
        return next((c for c in result.scalars() if c.id == category_id), None)

    async def _is_below(self, category_id: int, top_id: int) -> bool:
        """Whether a category hangs from ``top_id``, however deep. In a loop it does from itself."""
        rows = await self.session.execute(select(Category.id, Category.parent_id))
        parents = {row.id: row.parent_id for row in rows}
        above = parents.get(category_id)
        seen: set[int] = set()
        while above is not None and above != top_id and above not in seen:
            seen.add(above)
            above = parents.get(above)
        return above == top_id

    async def get(self, category_id: int) -> Category | None:
        result = await self.session.execute(
            select(Category)
            .options(_category_tree_load_options())
            .where(Category.id == category_id)
        )
        return result.scalar_one_or_none()

    async def _parent(self, parent_id: int) -> Category:
        result = await self.session.execute(select(Category).where(Category.id == parent_id))
        parent = result.scalar_one_or_none()
        if parent is None:
            raise NotFoundError(
                "The chosen parent category no longer exists.",
                message_key="errors.category.parent_not_found",
                field="parent_id",
            )
        return parent

    @staticmethod
    def _assert_type_matches_parent(category_type: CategoryType, parent: Category) -> None:
        """Reject mixed-type subtrees (child type must equal parent type)."""
        if parent.type != category_type:
            raise ConflictError(
                f"Category type '{category_type.value}' must match parent type "
                f"'{parent.type.value}'",
                message_key="errors.category.type_must_match_parent",
                params={"parent": parent.name},
                field="type",
            )

    async def _subcategories(self, category: Category) -> builtins.list[Category]:
        result = await self.session.execute(
            select(Category).where(Category.parent_id == category.id, Category.id != category.id)
        )
        return list(result.scalars())

    async def _assert_may_hang_under(self, parent: Category, category: Category | None) -> None:
        """The tree has two levels: a parent is a root, and its subcategories have none.

        That rules out a loop of any length as well. ``category`` is ``None`` for a new one.
        """
        if category is not None and parent.id == category.id:
            raise ValidationError(
                "A category cannot be its own parent.",
                message_key="errors.category.own_parent",
                field="parent_id",
            )
        if category is not None and await self._subcategories(category):
            raise ValidationError(
                "This category has subcategories, so it cannot become a subcategory.",
                message_key="errors.category.has_subcategories",
                field="parent_id",
            )
        if parent.parent_id is not None:
            raise ValidationError(
                f"'{parent.name}' is a subcategory, so it cannot have subcategories.",
                message_key="errors.category.parent_is_subcategory",
                params={"name": parent.name},
                field="parent_id",
            )

    @staticmethod
    def _name_exists(name: str) -> ConflictError:
        return ConflictError(
            f"Category name '{name}' already exists under the same parent",
            message_key="errors.category.name_exists",
            params={"name": name},
            field="name",
        )

    async def _assert_unique_name(
        self,
        *,
        name: str,
        parent_id: int | None,
        category_type: CategoryType,
        exclude_id: int | None = None,
    ) -> None:
        # A unique constraint treats NULL != NULL, so enforce
        # (name, parent_id, type) uniqueness manually for root categories.
        stmt = select(Category.id).where(
            Category.name_bidx == exact_index(name),
            Category.type == category_type,
        )
        if parent_id is None:
            stmt = stmt.where(Category.parent_id.is_(None))
        else:
            stmt = stmt.where(Category.parent_id == parent_id)
        if exclude_id is not None:
            stmt = stmt.where(Category.id != exclude_id)
        if (await self.session.execute(stmt.limit(1))).first() is not None:
            raise self._name_exists(name)

    async def _flush(self, *, name: str, parent_id: int | None) -> None:
        """Write one category, and say it in our words when the database refuses."""
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            if parent_id is not None:
                await self._parent(parent_id)
            raise self._name_exists(name) from exc

    async def _commit(self, *, name: str, parent_id: int | None) -> None:
        """Commit one category, and say it in our words when the database refuses."""
        await self._flush(name=name, parent_id=parent_id)
        await self.session.commit()

    async def create(self, data: CategoryCreate) -> Category:
        await lock_category_tree(self.session)
        if data.parent_id is not None:
            parent = await self._parent(data.parent_id)
            await self._assert_may_hang_under(parent, None)
            self._assert_type_matches_parent(data.type, parent)
        await self._assert_unique_name(
            name=data.name,
            parent_id=data.parent_id,
            category_type=data.type,
        )
        category = Category(**data.model_dump())
        self.session.add(category)
        await self._flush(name=data.name, parent_id=data.parent_id)
        # Load the children (none yet) while the tree is still locked, so the response
        # serializer never hits a lazy relationship. After the commit another member
        # may delete the parent, and this category goes with it: it was created all
        # the same, so the answer must not depend on a read after the lock is gone.
        created = await self.get(category.id)
        if created is None:
            raise KaletaError(f"Category id={category.id} not found after it was written")
        await self.session.commit()
        return created

    async def update(self, category_id: int, data: CategoryUpdate) -> Category | None:
        """Change what ``data`` names; a name or a type of ``None`` stays as it is.

        A rule is asked only about what changes: a category that broke it before the rule
        was there can still be renamed.
        """
        category = await self._get_to_change(category_id)
        if category is None:
            return None
        updates = data.model_dump(exclude_unset=True)
        name = updates.get("name") or category.name
        category_type = updates.get("type") or category.type
        parent_id = updates.get("parent_id", category.parent_id)
        moved = parent_id != category.parent_id
        retyped = category_type != category.type

        if category.is_subscriptions_root:
            self._assert_subscriptions_stay_a_root(
                parent_id=parent_id if moved else None,
                category_type=category_type if retyped else None,
            )
        if parent_id is not None and (moved or retyped):
            parent = await self._parent(parent_id)
            if moved:
                await self._assert_may_hang_under(parent, category)
            self._assert_type_matches_parent(category_type, parent)
        if retyped and any(c.type != category_type for c in await self._subcategories(category)):
            raise ConflictError(
                "The subcategories have the other type, so this one keeps its own.",
                message_key="errors.category.subcategories_have_other_type",
                field="type",
            )
        if moved or retyped or name != category.name:
            await self._assert_unique_name(
                name=name,
                parent_id=parent_id,
                category_type=category_type,
                exclude_id=category_id,
            )
        category.name = name
        category.type = category_type
        category.parent_id = parent_id
        await self._commit(name=name, parent_id=parent_id)
        # Re-fetch with selectinload so children are available for serialization.
        return await self.get(category_id)

    @staticmethod
    def _assert_subscriptions_stay_a_root(
        *, parent_id: int | None, category_type: CategoryType | None
    ) -> None:
        """The flagged root is an expense category at the top: ``None`` leaves it as it is.

        Under a parent it would go when the parent is deleted.
        """
        if parent_id is not None:
            raise ConflictError(
                "The Subscriptions category stays at the top level.",
                message_key="errors.category.subscriptions_root_place",
                field="parent_id",
            )
        if category_type not in (None, CategoryType.EXPENSE):
            raise ConflictError(
                "The Subscriptions category stays an expense category.",
                message_key="errors.category.subscriptions_root_type",
                field="type",
            )

    async def delete(self, category_id: int) -> bool:
        category = await self._get_to_change(category_id)
        if category is None:
            return False
        if category.is_subscriptions_root:
            # Deleting it would cascade away the whole subscriptions subtree and
            # null the linked transactions; the subscriptions panel and the
            # unplanned radar both read this flagged root. Protect it.
            raise ConflictError(
                "The Subscriptions category is used by the subscriptions tracker "
                "and cannot be deleted.",
                message_key="errors.category.subscriptions_root_protected",
            )
        subscriptions_id = await self.session.scalar(
            select(Category.id).where(Category.is_subscriptions_root.is_(True)).limit(1)
        )
        if subscriptions_id is not None and await self._is_below(subscriptions_id, category_id):
            raise ConflictError(
                "The Subscriptions category is inside this one. Move it to the top level first.",
                message_key="errors.category.subscriptions_root_inside",
            )
        await self.session.delete(category)
        await self.session.commit()
        return True

    @staticmethod
    def sort_with_children(categories: builtins.list[Category]) -> builtins.list[Category]:
        """Return categories sorted so each parent is immediately followed by its children."""
        children_by_parent: dict[int, list[Category]] = {}
        for category in categories:
            if category.parent_id:
                children_by_parent.setdefault(category.parent_id, []).append(category)
        result: builtins.list[Category] = []
        for parent in by_name(c for c in categories if c.parent_id is None):
            result.append(parent)
            result.extend(by_name(children_by_parent.get(parent.id, [])))
        return result

    @staticmethod
    def build_option_labels(categories: builtins.list[Category]) -> dict[int, str]:
        """Build ``{id: label}`` with hierarchical labels like ``Fuel → Toyota``."""
        cats_by_id = {c.id: c for c in categories}
        result: dict[int, str] = {}
        roots = by_name(
            c for c in categories if c.parent_id is None or c.parent_id not in cats_by_id
        )
        for root in roots:
            result[root.id] = root.name
            for child in by_name(c for c in categories if c.parent_id == root.id):
                result[child.id] = f"{root.name} \u2192 {child.name}"
        return result

    async def list_options(self, type: CategoryType | None = None) -> builtins.list[CategoryOption]:
        """The lines of a category picker: each root, followed by its children."""
        categories = await self.list(type=type)
        types = {category.id: category.type for category in categories}
        labels = self.build_option_labels(categories)
        return [
            CategoryOption(id=id_, label=label, type=types[id_]) for id_, label in labels.items()
        ]

    # ── Subscriptions-tree helpers ────────────────────────────────────────

    async def get_subscriptions_root(self) -> Category | None:
        """Return the single root category flagged as the Subscriptions tree."""
        result = await self.session.execute(
            select(Category)
            .options(_category_tree_load_options())
            .where(Category.is_subscriptions_root.is_(True))
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_subscription_children(self) -> builtins.list[Category]:
        """Direct children of the Subscriptions root, ordered by name.

        Returns an empty list if the root doesn't exist yet.
        """
        root = await self.get_subscriptions_root()
        if root is None:
            return []
        result = await self.session.execute(select(Category).where(Category.parent_id == root.id))
        return by_name(result.scalars().all())

    async def subscription_category_ids(self) -> set[int]:
        """Return the id set: root + every direct child. Used as a membership test."""
        root = await self.get_subscriptions_root()
        if root is None:
            return set()
        ids = {root.id}
        result = await self.session.execute(
            select(Category.id).where(Category.parent_id == root.id)
        )
        ids.update(result.scalars().all())
        return ids

    #: Blind indexes of the purpose children that are *unique* to the new scheme —
    #: both locales, minus the shared "Other"/"Inne" catch-all. Their presence is the
    #: signal that a tree is already organised by purpose, so a second locale's set is
    #: never added beside it (``subscriptions-categories``).
    @staticmethod
    def _distinct_purpose_bidx() -> set[str | None]:
        shared = {exact_index("Other"), exact_index("Inne")}
        names = (*SUBSCRIPTION_PURPOSE_CHILDREN, *SUBSCRIPTION_PURPOSE_CHILDREN_PL)
        return {exact_index(name) for name in names} - shared

    @staticmethod
    def default_purpose_children(language: str) -> builtins.list[str]:
        """The purpose child names a fresh tree is seeded with, in *language*."""
        if language.startswith("pl"):
            return list(SUBSCRIPTION_PURPOSE_CHILDREN_PL)
        return list(SUBSCRIPTION_PURPOSE_CHILDREN)

    async def ensure_subscriptions_root_and_children(
        self, child_names: builtins.list[str] | None = None
    ) -> Category:
        """Create the Subscriptions root + default children if missing.

        Idempotent — safe to call from seeds. The default children are the English
        purpose names; a caller that knows the family's language passes its own
        (``child_names``). A tree that already carries purpose children in *any*
        language is left as it is — adding a second locale's set would show every
        group twice. Returns the root.
        """
        # Two pages that set the tree up at once would each add the children.
        await lock_category_tree(self.session)
        root = await self.get_subscriptions_root()
        if root is None:
            root = Category(
                name="Subscriptions",
                type=CategoryType.EXPENSE,
                is_subscriptions_root=True,
            )
            self.session.add(root)
            await self.session.flush()
        defaults = child_names if child_names is not None else list(SUBSCRIPTION_PURPOSE_CHILDREN)
        existing = await self.list_subscription_children()
        # Match by blind index, not the raw name: it is encryption- and
        # case-stable, so a re-run never files a child twice.
        filed = {c.name_bidx for c in existing}
        if not (filed & self._distinct_purpose_bidx()):
            for name in defaults:
                if exact_index(name) not in filed:
                    self.session.add(
                        Category(name=name, type=CategoryType.EXPENSE, parent_id=root.id)
                    )
        await self._prune_empty_cadence_children(root.id)
        # One commit for the root, its children and the pruning: all of it or none.
        await self.session.commit()
        return await self.get(root.id)  # type: ignore[return-value]

    async def subscriptions_tree_ready(self) -> bool:
        """Whether ``ensure_subscriptions_root_and_children`` would change nothing.

        It would add the root or the purpose children when they are missing, and
        remove a billing-period child nothing refers to. Reads only.
        """
        root = await self.get_subscriptions_root()
        if root is None:
            return False
        children = await self.list_subscription_children()
        if not {c.name_bidx for c in children} & self._distinct_purpose_bidx():
            return False
        cadence = {exact_index(name) for name in SUBSCRIPTION_CADENCE_CHILDREN}
        for child in children:
            if child.name_bidx in cadence and not await self._category_is_referenced(child.id):
                return False
        return True

    async def _prune_empty_cadence_children(self, root_id: int) -> None:
        """Remove a shipped cadence child nobody renamed, filed a charge under, or nested.

        The old billing-period children (``subscriptions-categories``). A child a
        member edited (a different name), or that anything references, is theirs and
        stays. Matched by blind index, so it works without the name in the clear. The
        shared "Other"/"Inne" catch-all is not a cadence name, so it is never removed.
        """
        cadence = {exact_index(name) for name in SUBSCRIPTION_CADENCE_CHILDREN}
        children = await self.session.execute(select(Category).where(Category.parent_id == root_id))
        for child in children.scalars().all():
            if child.name_bidx in cadence and not await self._category_is_referenced(child.id):
                await self.session.delete(child)
        await self.session.flush()

    async def _category_is_referenced(self, category_id: int) -> bool:
        """Whether any row anywhere points at this category (so it must not be removed)."""
        from kaleta.models.budget import Budget
        from kaleta.models.categorisation_rule import CategorisationRule
        from kaleta.models.irregular_item import IrregularItem
        from kaleta.models.planned_transaction import PlannedTransaction
        from kaleta.models.reserve_fund import ReserveFund
        from kaleta.models.subscription import Subscription
        from kaleta.models.transaction import Transaction, TransactionSplit

        checks = (
            (Category.id, Category.parent_id == category_id),
            (Transaction.id, Transaction.category_id == category_id),
            (TransactionSplit.id, TransactionSplit.category_id == category_id),
            (Budget.id, Budget.category_id == category_id),
            (PlannedTransaction.id, PlannedTransaction.category_id == category_id),
            (Subscription.id, Subscription.category_id == category_id),
            (CategorisationRule.id, CategorisationRule.category_id == category_id),
            (ReserveFund.id, ReserveFund.backing_category_id == category_id),
            (IrregularItem.id, IrregularItem.category_id == category_id),
        )
        for col, where in checks:
            found = await self.session.execute(select(col).where(where).limit(1))
            if found.first() is not None:
                return True
        return False
