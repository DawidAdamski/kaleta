// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The three charts of the money widgets, as `dashboard_widgets/cashflow_chart.py`,
 * `savings_rate_trend.py` and `net_worth_trend.py` drew them. Amounts become positions
 * here; nothing is added up.
 */
import {
  BODY,
  MONO,
  type ChartColours,
  type ChartOption,
  type BarSeriesOption,
  type LineSeriesOption,
} from '../../../components/charts';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { monthCode, shortMonth } from '../../reports/rates';

type CashflowMonth = components['schemas']['CashflowMonthResponse'];
type RateMonth = components['schemas']['SavingsRateMonthResponse'];
type NetWorthMonth = components['schemas']['NetWorthMonth'];

/** The faces of the axes, as `chart_utils.AXIS_LABEL_MONO` and `_BODY` set them. */
const Y_LABEL = { fontFamily: MONO, fontSize: 10.5 } as const;
const X_LABEL = { fontFamily: BODY, fontSize: 11.5 } as const;
/** `1f`'s month names under the phone sketch. */
const X_LABEL_NARROW = { fontFamily: BODY, fontSize: 10.5 } as const;

/** How solid an area under a line is (`CHART_ACCENT_FILL`). */
const ACCENT_FILL = 0.18;

/** A bar as a share of its month (artboard `1c`: 50px on a 182px step; `1f`: 26 on 56). */
const BAR_WIDTH = '27%';
const BAR_WIDTH_NARROW = '46%';

/** `1f`'s faded spending, `#C08C7E`: the expense ink at this opacity on the ground. */
const PAST_EXPENSE_OPACITY = 0.6;

function axes(colours: ChartColours) {
  return {
    axisLine: { show: false, lineStyle: { color: colours.border } },
    splitLine: { lineStyle: { color: colours.border } },
  };
}

/** The bars of income and spending, and on the desktop the net as a line. */
function cashflowSeries(
  months: readonly CashflowMonth[],
  colours: ChartColours,
  narrow: boolean,
): (BarSeriesOption | LineSeriesOption)[] {
  const barWidth = narrow ? BAR_WIDTH_NARROW : BAR_WIDTH;
  // The zero rule, darker than the gridlines: on the phone the one rule there is.
  const zeroRule: BarSeriesOption['markLine'] = {
    silent: true,
    symbol: 'none',
    label: { show: false },
    lineStyle: { type: 'solid', color: colours.border },
    data: [{ yAxis: 0 }],
  };
  // On the phone (`1f`) the month in progress stands out: its income in ink, and the
  // spending of the months before it faded to `#C08C7E`.
  const last = months.length - 1;
  const income = months.map((m, i) =>
    narrow && i === last
      ? { value: Number(m.income), itemStyle: { color: colours.ink } }
      : Number(m.income),
  );
  const expenses = months.map((m, i) =>
    narrow && i !== last
      ? { value: -Number(m.expenses), itemStyle: { opacity: PAST_EXPENSE_OPACITY } }
      : -Number(m.expenses),
  );
  const bars: BarSeriesOption[] = [
    {
      name: t('common.income'),
      type: 'bar',
      stack: 'cashflow',
      barWidth,
      data: income,
      itemStyle: { color: colours.income, borderRadius: 3 },
    },
    {
      name: t('common.expense'),
      type: 'bar',
      stack: 'cashflow',
      barWidth,
      data: expenses,
      itemStyle: { color: colours.expense, borderRadius: 3 },
      markLine: zeroRule,
    },
  ];
  if (narrow) return bars;
  const net: LineSeriesOption = {
    name: t('dashboard.net'),
    type: 'line',
    data: months.map((m) => Number(m.net)),
    itemStyle: { color: colours.surface, borderColor: colours.accentLight, borderWidth: 2.5 },
    lineStyle: { width: 2.5, color: colours.accentLight },
    // Over the bars: on their level the paper discs were lost behind them.
    z: 5,
    symbol: 'circle',
    symbolSize: 9,
  };
  return [...bars, net];
}

/** The month names; on the phone every one of them, the month in progress in ink. */
function monthAxisLabel(labels: readonly string[], colours: ChartColours, narrow: boolean) {
  if (!narrow) return { ...X_LABEL, color: colours.muted };
  const current = labels.at(-1) ?? '';
  return {
    ...X_LABEL_NARROW,
    color: colours.muted,
    interval: 0,
    formatter: (value: string) => (value === current ? `{cur|${value}}` : value),
    rich: { cur: { ...X_LABEL_NARROW, fontWeight: 600, color: colours.ink } },
  };
}

/**
 * Six months of income up and spending down, with the net as a line. `narrow` is
 * artboard `1f`'s sketch of the same: no figures up the side, no gridlines, no line,
 * and the month in progress named in ink.
 */
export function cashflowOption(
  months: readonly CashflowMonth[],
  colours: ChartColours,
  narrow: boolean,
): ChartOption {
  const labels = months.map((m) => shortMonth(m.month));
  return {
    // Drawn at once: a dashboard is read at a glance, and the net line's discs only
    // appeared once its animation had run.
    animation: false,
    textStyle: { fontFamily: BODY },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, renderMode: 'richText' },
    grid: narrow
      ? { left: 0, right: 0, top: 4, bottom: 0, containLabel: true }
      : // The plot runs to 16px inside the card, as `1c`'s gridlines do.
        { left: '3%', right: 16, top: 12, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      axisLabel: monthAxisLabel(labels, colours, narrow),
      axisTick: { show: false },
      ...axes(colours),
    },
    yAxis: {
      type: 'value',
      axisLabel: narrow ? { show: false } : { ...Y_LABEL, color: colours.muted },
      ...axes(colours),
      // Hairline gridlines and a darker zero line, as `1c` draws them.
      splitLine: { show: !narrow, lineStyle: { color: colours.hairline } },
    },
    series: cashflowSeries(months, colours, narrow),
  };
}

function trendLine(name: string, data: (number | null)[], colours: ChartColours): LineSeriesOption {
  return {
    name,
    type: 'line',
    data,
    smooth: true,
    itemStyle: { color: colours.accent },
    lineStyle: { width: 2, color: colours.accent },
    areaStyle: { color: colours.accent, opacity: ACCENT_FILL },
  };
}

function trendOption(
  labels: string[],
  line: LineSeriesOption,
  unit: string,
  colours: ChartColours,
): ChartOption {
  return {
    textStyle: { fontFamily: BODY },
    tooltip: { trigger: 'axis', renderMode: 'richText' },
    grid: { left: '3%', right: '4%', bottom: '8%', containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      axisLabel: { color: colours.muted },
      ...axes(colours),
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: colours.muted, formatter: `{value}${unit}` },
      ...axes(colours),
    },
    series: [line],
  };
}

/** Six months of the savings rate; a month without income is a gap in the line. */
export function savingsRateOption(
  months: readonly RateMonth[],
  colours: ChartColours,
): ChartOption {
  return trendOption(
    months.map((m) => monthCode(m.year, m.month)),
    trendLine(
      t('dashboard_widgets.savings_rate_trend'),
      months.map((m) => (m.rate_pct === null ? null : Number(m.rate_pct))),
      colours,
    ),
    '%',
    colours,
  );
}

/** Twelve months of net worth, in the member's currency. */
export function netWorthTrendOption(
  history: readonly NetWorthMonth[],
  currency: string,
  colours: ChartColours,
): ChartOption {
  const line = trendLine(
    t('dashboard_widgets.net_worth'),
    history.map((m) => Number(m.net_worth)),
    colours,
  );
  return trendOption(
    history.map((m) => monthCode(m.year, m.month)),
    { ...line, symbol: 'circle', symbolSize: 5 },
    ` ${currency}`,
    colours,
  );
}
