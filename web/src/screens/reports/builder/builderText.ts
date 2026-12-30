// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The words of the report builder: the sentence's parts, the result's title and
 * labels, and its figures. Which charts, columns and limits a query allows comes
 * from the API (`ReportOptions`); here it is only said.
 */
import type { components } from '../../../generated/api';
import { currentLanguage, t, type MessageKey } from '../../../i18n';
import { figuresText, signedFiguresText } from '../../../money';

export type Config = components['schemas']['ReportConfigSchema'];
export type Options = components['schemas']['ReportOptions'];
export type Label = components['schemas']['ReportLabel'];
export type RunAnswer = components['schemas']['ReportRunResponse'];
export type Dimension = Config['dimension'];
export type Metric = Config['metric'];
export type ChartType = Config['chart_type'];
export type Preset = Config['date_preset'];
export type TypeName = NonNullable<Config['transaction_types']>[number];
export type Column = NonNullable<Config['columns']>[number];
export type Window = Config['window'];

/** The rail's and the menus' order, as the old page offered them. */
export const DIMENSIONS: readonly Dimension[] = [
  'category',
  'account',
  'month',
  'year',
  'type',
  'institution',
  'weekday',
];
export const METRICS: readonly Metric[] = ['sum', 'count', 'avg'];
export const TYPES: readonly TypeName[] = ['expense', 'income', 'transfer'];
export const PRESETS: readonly Preset[] = [
  'all_time',
  'this_month',
  'last_month',
  'this_year',
  'last_year',
  'last_30',
  'last_90',
  'last_12_months',
  'custom',
];
export const COLUMNS: readonly Column[] = ['share', 'rank', 'change', 'moving_avg'];
export const WINDOWS: readonly Window[] = [3, 6, 12];
/** The limits the menu offers at once; the field under them takes any other. */
export const TOP_N_CHOICES: readonly number[] = [5, 10, 20, 50, 0];

/** The five chart squares, with the glyph each one wears. */
export const CHARTS: readonly { readonly type: ChartType; readonly icon: string }[] = [
  { type: 'bar', icon: 'bar_chart' },
  { type: 'line', icon: 'show_chart' },
  { type: 'pie', icon: 'pie_chart' },
  { type: 'donut', icon: 'donut_large' },
  { type: 'table', icon: 'table_chart' },
];

/** A new report's query, until the API answers with its own (`POST /builder/options`). */
export const NEW_QUERY: Config = {
  dimension: 'category',
  series: null,
  metric: 'sum',
  chart_type: 'bar',
  transaction_types: ['expense'],
  date_preset: 'this_year',
  date_from: null,
  date_to: null,
  account_ids: [],
  category_ids: [],
  top_n: 10,
  columns: [],
  window: 3,
};

const DIMENSION_KEYS: Readonly<Record<Dimension, MessageKey>> = {
  category: 'reports.dim_category',
  account: 'reports.dim_account',
  month: 'reports.dim_month',
  year: 'reports.dim_year',
  type: 'reports.dim_type_short',
  institution: 'reports.dim_institution',
  weekday: 'reports.dim_weekday',
};
const RAIL_METRIC_KEYS: Readonly<Record<Metric, MessageKey>> = {
  sum: 'reports.rail_metric_sum',
  count: 'reports.metric_count',
  avg: 'reports.metric_avg',
};
const SENTENCE_METRIC_KEYS: Readonly<Record<Metric, MessageKey>> = {
  sum: 'reports.sentence_metric_sum',
  count: 'reports.sentence_metric_count',
  avg: 'reports.sentence_metric_avg',
};
/** What a table's figure column is headed with, as on the old page. */
const METRIC_HEADER_KEYS: Readonly<Record<Metric, MessageKey>> = {
  sum: 'reports.metric_sum',
  count: 'reports.metric_count',
  avg: 'reports.metric_avg',
};
const TYPE_KEYS: Readonly<Record<TypeName, MessageKey>> = {
  expense: 'reports.type_expense',
  income: 'reports.type_income',
  transfer: 'reports.type_transfer',
};
const SENTENCE_TYPE_KEYS: Readonly<Record<TypeName, MessageKey>> = {
  expense: 'reports.sentence_type_expense',
  income: 'reports.sentence_type_income',
  transfer: 'reports.sentence_type_transfer',
};
const PRESET_KEYS: Readonly<Record<Preset, MessageKey>> = {
  all_time: 'reports.preset_all',
  this_month: 'reports.preset_this_month',
  last_month: 'reports.preset_last_month',
  this_year: 'reports.preset_this_year',
  last_year: 'reports.preset_last_year',
  last_30: 'reports.preset_last_30',
  last_90: 'reports.preset_last_90',
  last_12_months: 'reports.preset_last_12',
  custom: 'reports.preset_custom',
};
const SENTENCE_PRESET_KEYS: Readonly<Record<Preset, MessageKey>> = {
  all_time: 'reports.sentence_preset_all',
  this_month: 'reports.sentence_preset_this_month',
  last_month: 'reports.sentence_preset_last_month',
  this_year: 'reports.sentence_preset_this_year',
  last_year: 'reports.sentence_preset_last_year',
  last_30: 'reports.sentence_preset_last_30',
  last_90: 'reports.sentence_preset_last_90',
  last_12_months: 'reports.sentence_preset_last_12',
  custom: 'reports.sentence_preset_custom',
};
const CHART_KEYS: Readonly<Record<ChartType, MessageKey>> = {
  bar: 'reports.chart_bar',
  line: 'reports.chart_line',
  pie: 'reports.chart_pie',
  donut: 'reports.chart_donut',
  table: 'reports.chart_table',
};
/** Postgres counts the days of the week from Sunday, 0. */
const WEEKDAY_KEYS: readonly MessageKey[] = [
  'payment_calendar.wd_full_sun',
  'payment_calendar.wd_full_mon',
  'payment_calendar.wd_full_tue',
  'payment_calendar.wd_full_wed',
  'payment_calendar.wd_full_thu',
  'payment_calendar.wd_full_fri',
  'payment_calendar.wd_full_sat',
];

export function dimensionText(dimension: Dimension): string {
  return t(DIMENSION_KEYS[dimension]);
}

export function railMetricText(metric: Metric): string {
  return t(RAIL_METRIC_KEYS[metric]);
}

export function metricText(metric: Metric): string {
  return t(SENTENCE_METRIC_KEYS[metric]);
}

export function metricHeader(metric: Metric): string {
  return t(METRIC_HEADER_KEYS[metric]);
}

export function typeText(type: TypeName): string {
  return t(TYPE_KEYS[type]);
}

export function presetText(preset: Preset): string {
  return t(PRESET_KEYS[preset]);
}

export function chartText(chart: ChartType): string {
  return t(CHART_KEYS[chart]);
}

/** "3-month average": a derived column as the sentence and the menu name it. */
export function columnText(column: Column, window: Window): string {
  if (column === 'moving_avg') return t('reports.col_moving_avg', { window });
  return t(`reports.col_${column}`);
}

/** The types a query is for: "expenses", "expenses + income", or "all types". */
export function typesText(types: readonly TypeName[]): string {
  const chosen = TYPES.filter((type) => types.includes(type));
  if (chosen.length === TYPES.length) return t('reports.sentence_types_all');
  return chosen.map((type) => t(SENTENCE_TYPE_KEYS[type])).join(' + ');
}

/** The preset's own name, or the two days of a custom range. */
export function periodText(config: Config): string {
  if (config.date_preset !== 'custom') return t(SENTENCE_PRESET_KEYS[config.date_preset]);
  const from = config.date_from ?? '';
  const to = config.date_to ?? '';
  if (from && to) return `${from} – ${to}`;
  if (from) return t('reports.sentence_from_date', { date: from });
  if (to) return t('reports.sentence_to_date', { date: to });
  return t(SENTENCE_PRESET_KEYS.custom);
}

/** "10", "no limit", or "all periods" where the API says a trend draws them all. */
export function topNText(topN: number, applies: boolean): string {
  if (!applies) return t('reports.sentence_all_periods');
  return topN > 0 ? String(topN) : t('reports.sentence_no_limit');
}

/** "share and 3-month average": the columns the query will draw. */
export function columnsText(columns: readonly Column[], window: Window): string {
  const names = columns.map((column) => columnText(column, window));
  const last = names.pop();
  if (last === undefined) return '';
  return names.length === 0 ? last : `${names.join(', ')} ${t('reports.sentence_and')} ${last}`;
}

const TITLE_TYPE_KEYS: Readonly<Record<TypeName, MessageKey>> = {
  expense: 'reports.title_type_expense',
  income: 'reports.title_type_income',
  transfer: 'reports.title_type_transfer',
};
const TITLE_DIMENSION_KEYS: Readonly<Record<Dimension, MessageKey>> = {
  category: 'reports.title_dim_category',
  account: 'reports.title_dim_account',
  month: 'reports.title_dim_month',
  year: 'reports.title_dim_year',
  type: 'reports.title_dim_type',
  institution: 'reports.title_dim_institution',
  weekday: 'reports.title_dim_weekday',
};

/** `2026-09-30` as "September 2026", or "September" where the year is said after it. */
function monthText(iso: string, withYear: boolean): string {
  const [year = 1970, month = 1] = iso.split('-').map(Number);
  return new Intl.DateTimeFormat(currentLanguage(), {
    month: 'long',
    ...(withYear ? { year: 'numeric' } : {}),
    timeZone: 'UTC',
  }).format(Date.UTC(year, month - 1, 1));
}

/** "January – September 2026": the months a run covered, from the days the API names. */
export function coveredText(
  from: string | null | undefined,
  to: string | null | undefined,
): string {
  if (!from && !to) return t('reports.title_all_time');
  if (!to) return t('reports.sentence_from_date', { date: monthText(from ?? '', true) });
  if (!from) return t('reports.sentence_to_date', { date: monthText(to, true) });
  if (from.slice(0, 7) === to.slice(0, 7)) return monthText(to, true);
  const sameYear = from.slice(0, 4) === to.slice(0, 4);
  return `${monthText(from, !sameYear)} – ${monthText(to, true)}`;
}

/** "Expenses by category, January – September 2026": what the result below is of. */
export function resultTitle(run: RunAnswer): string {
  const { config } = run;
  const types = config.transaction_types ?? [];
  const title = t('reports.result_title', {
    types:
      types.length === TYPES.length
        ? t('reports.title_types_all')
        : TYPES.filter((type) => types.includes(type))
            .map((type) => t(TITLE_TYPE_KEYS[type]))
            .join(' + '),
    dimension: t(TITLE_DIMENSION_KEYS[config.dimension]),
    period: coveredText(run.date_from, run.date_to),
  });
  return run.options.active_columns.includes('moving_avg')
    ? `${title}, ${columnText('moving_avg', config.window)}`
    : title;
}

/** A row's or a series' label in the reader's words; names pass through as they are. */
export function labelText(label: Label): string {
  switch (label.kind) {
    case 'uncategorised':
      return t('reports.uncategorised');
    case 'no_institution':
      return t('reports.no_institution');
    case 'other':
      return t('reports.other_row');
    case 'weekday': {
      const key = WEEKDAY_KEYS[Number(label.value)];
      return key === undefined ? label.value : t(key);
    }
    case 'type': {
      const type = TYPES.find((each) => each === label.value);
      return type === undefined ? label.value : typeText(type);
    }
    default:
      return label.value;
  }
}

/** `2 700.00`: a figure grouped with spaces, as the old builder wrote its rows. */
export function figureText(amount: string): string {
  return figuresText(amount).replace(/,/g, ' ');
}

/** `—` where a derived figure does not exist (a first period, a window not yet full). */
export function optionalFigure(amount: string | null | undefined): string {
  return amount === null || amount === undefined ? '—' : figureText(amount);
}

export function signedFigure(amount: string | null | undefined): string {
  return amount === null || amount === undefined ? '—' : signedFiguresText(amount);
}

const WHOLE_PERCENT = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const SIGNED_PERCENT = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 0,
  signDisplay: 'always',
});

/** `38%`: a share as the API sends it, a percent, to the whole. */
export function shareText(share: number | null | undefined): string {
  return share === null || share === undefined ? '—' : `${WHOLE_PERCENT.format(share)}%`;
}

/** `-22%`; `—` from nothing, where there is no change to be a percentage of. */
export function changePctText(pct: number | null | undefined): string {
  return pct === null || pct === undefined ? '—' : `${SIGNED_PERCENT.format(pct)}%`;
}

/** The headers of the derived columns: Share, #, Δ and Δ %, MA(3). */
export function derivedHeaders(columns: readonly Column[], window: Window): string[] {
  return columns.flatMap((column) => {
    switch (column) {
      case 'share': {
        const word = t('reports.col_share');
        return [word.charAt(0).toUpperCase() + word.slice(1)];
      }
      case 'rank':
        return ['#'];
      case 'change':
        return ['Δ', 'Δ %'];
      default:
        return [t('reports.col_head_ma', { window })];
    }
  });
}

interface Derived {
  readonly share?: number | null;
  readonly rank?: number | null;
  readonly change?: string | null;
  readonly change_pct?: number | null;
  readonly moving_avg?: string | null;
}

/** What one row's or cell's derived columns read, in the order of `derivedHeaders`. */
export function derivedTexts(cell: Derived, columns: readonly Column[]): string[] {
  return columns.flatMap((column) => {
    switch (column) {
      case 'share':
        return [shareText(cell.share)];
      case 'rank':
        return [cell.rank === null || cell.rank === undefined ? '—' : String(cell.rank)];
      case 'change':
        return [signedFigure(cell.change), changePctText(cell.change_pct)];
      default:
        return [optionalFigure(cell.moving_avg)];
    }
  });
}

/** How many shades the bar ramp has: artboard `3e` shades ten bars with six greens. */
const RAMP_STEPS = 6;

/**
 * The fill of the bar at `rank` of `count`, darkest first: a ranking read without a
 * legend. The first bar takes the darkest shade and the last the lightest; ten bars
 * go 1, 2, 3, 3, 4, 4, 5, 5, 6, 6, as the artboard shades them.
 */
export function rampColour(rank: number, count: number): string {
  const step = count <= 1 ? 1 : 1 + Math.ceil((rank * (RAMP_STEPS - 1)) / (count - 1));
  return `var(--k-ramp-${step})`;
}

/** Each bar's length, a percent of the longest one: drawn, never added up. */
export function barWidths(values: readonly string[]): number[] {
  const sizes = values.map((value) => Math.abs(Number(value)));
  const widest = Math.max(0, ...sizes);
  return sizes.map((size) => (widest > 0 ? (size / widest) * 100 : 0));
}
