// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The ledger's filters, page and grouping, as the address bar carries them.
 *
 * A link from another screen (`/transactions?account_id=3`) opens the ledger filtered,
 * and a reload keeps what was on screen. What the address says is checked here, not
 * trusted: a value out of range is left out, and the API decides the rest.
 */
import type { LocationQuery, LocationQueryRaw } from 'vue-router';
import type { components } from '../../generated/api';
import type { Session } from '../../api/session';

export type TransactionType = components['schemas']['TransactionType'];
export type PageSize = Session['transactions_page_size'];
export type Grouping = Session['transactions_grouping'];

/** The sizes the page offers, those of `LedgerPageSize` on the server. */
export const PAGE_SIZES = [50, 100, 200, 500] as const satisfies readonly PageSize[];
// A size the server adds and this list lacks is a compile error.
type Missing = Exclude<PageSize, (typeof PAGE_SIZES)[number]>;
export const EVERY_SIZE_OFFERED: [Missing] extends [never] ? true : never = true;

export const GROUPINGS = ['none', 'week', 'month'] as const satisfies readonly Grouping[];
export const TYPES = [
  'income',
  'expense',
  'transfer',
] as const satisfies readonly TransactionType[];

/** The API's limits: ids of a PostgreSQL `integer`, at most 1,000 of them, 200 characters. */
const MAX_ID = 2 ** 31 - 1;
const MAX_IDS = 1000;
export const SEARCH_MAX = 200;

export interface LedgerQuery {
  readonly account_ids: readonly number[];
  readonly category_ids: readonly number[];
  readonly tag_ids: readonly number[];
  readonly user_ids: readonly number[];
  readonly types: readonly TransactionType[];
  readonly date_from: string | null;
  readonly date_to: string | null;
  readonly search: string;
  readonly page: number;
  readonly page_size: PageSize;
  readonly grouping: Grouping;
}

/** What the ledger opens with when the address says nothing: Settings' choice. */
export interface LedgerDefaults {
  readonly page_size: PageSize;
  readonly grouping: Grouping;
}

/** The name of each list in the address, singular as the links of other screens write it. */
const LISTS = {
  account_ids: 'account_id',
  category_ids: 'category_id',
  tag_ids: 'tag_id',
  user_ids: 'user_id',
} as const;

type ListName = keyof typeof LISTS;

function values(query: LocationQuery, name: string): string[] {
  const value = query[name];
  const all = Array.isArray(value) ? value : [value];
  return all.filter((one): one is string => typeof one === 'string');
}

function ids(query: LocationQuery, name: string): number[] {
  const found = values(query, name)
    .filter((text) => /^\d{1,10}$/.test(text))
    .map(Number)
    .filter((id) => id >= 1 && id <= MAX_ID);
  return [...new Set(found)].slice(0, MAX_IDS);
}

function one<Value extends string | number>(
  text: string | undefined,
  allowed: readonly Value[],
  otherwise: Value,
): Value {
  return allowed.find((value) => String(value) === text) ?? otherwise;
}

function day(text: string | undefined): string | null {
  return text !== undefined && /^\d{4}-\d{2}-\d{2}$/.test(text) ? text : null;
}

export function parseQuery(query: LocationQuery, defaults: LedgerDefaults): LedgerQuery {
  const first = (name: string): string | undefined => values(query, name)[0];
  const page = Number(first('page'));
  return {
    account_ids: ids(query, LISTS.account_ids),
    category_ids: ids(query, LISTS.category_ids),
    tag_ids: ids(query, LISTS.tag_ids),
    user_ids: ids(query, LISTS.user_ids),
    types: [...new Set(values(query, 'type'))].filter((type): type is TransactionType =>
      (TYPES as readonly string[]).includes(type),
    ),
    date_from: day(first('date_from')),
    date_to: day(first('date_to')),
    search: [...(first('search') ?? '')].slice(0, SEARCH_MAX).join(''),
    page: Number.isInteger(page) && page >= 1 && page <= MAX_ID ? page : 1,
    page_size: one(first('page_size'), PAGE_SIZES, defaults.page_size),
    grouping: one(first('grouping'), GROUPINGS, defaults.grouping),
  };
}

/** The address of `query`, without what equals the defaults. */
export function queryOf(query: LedgerQuery, defaults: LedgerDefaults): LocationQueryRaw {
  const out: LocationQueryRaw = {};
  for (const [list, name] of Object.entries(LISTS) as [ListName, string][]) {
    if (query[list].length) out[name] = query[list].map(String);
  }
  if (query.types.length) out.type = [...query.types];
  if (query.date_from) out.date_from = query.date_from;
  if (query.date_to) out.date_to = query.date_to;
  if (query.search) out.search = query.search;
  if (query.page !== 1) out.page = String(query.page);
  if (query.page_size !== defaults.page_size) out.page_size = String(query.page_size);
  if (query.grouping !== defaults.grouping) out.grouping = query.grouping;
  return out;
}

/** The filters, without page, size and grouping: what "Clear all" clears. */
export const NO_FILTERS = {
  account_ids: [],
  category_ids: [],
  tag_ids: [],
  user_ids: [],
  types: [],
  date_from: null,
  date_to: null,
  search: '',
} as const satisfies Partial<LedgerQuery>;

/** How many chips carry a value; the two ends of the date range are one chip. */
export function filterCount(query: LedgerQuery): number {
  return [
    query.date_from !== null || query.date_to !== null,
    query.account_ids.length > 0,
    query.category_ids.length > 0,
    query.types.length > 0,
    query.tag_ids.length > 0,
    query.user_ids.length > 0,
    query.search !== '',
  ].filter(Boolean).length;
}

/** Whether two queries ask for the same rows. */
export function sameQuery(a: LedgerQuery, b: LedgerQuery): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}
