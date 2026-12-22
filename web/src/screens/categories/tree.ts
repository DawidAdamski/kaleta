// SPDX-License-Identifier: AGPL-3.0-or-later
import type { components } from '../../generated/api';

export type Category = components['schemas']['CategoryResponse'];
export type CategoryType = components['schemas']['CategoryType'];

/** A category where the tree shows it. */
export interface Place {
  readonly category: Category;
  readonly parent: Category | null;
}

/**
 * Whether it is the root of the subscriptions, or has it below: old data may. The API
 * refuses to delete either.
 */
export function holdsSubscriptions(category: Category): boolean {
  return (
    category.is_subscriptions_root === true || (category.children ?? []).some(holdsSubscriptions)
  );
}

/**
 * A root and everything under it, as rows. There are two levels; data from before that
 * rule may have more, and those rows stand with the second.
 */
export function places(category: Category, parent: Category | null = null): Place[] {
  return [
    { category, parent },
    ...(category.children ?? []).flatMap((child) => places(child, category)),
  ];
}
