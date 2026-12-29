// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The stacked chart of assets and liabilities (artboard `3b`): `net_worth_chart_options`
 * of the old page, drawn by the same library. The liabilities are stacked on the
 * assets, so the top edge is both sides together, and net worth stays the headline's
 * figure. Amounts become positions here; nothing is added up.
 */
import {
  BODY,
  MONO,
  type ChartColours,
  type ChartOption,
  type LineSeriesOption,
} from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { monthLabel } from './netWorthText';

type Month = components['schemas']['NetWorthMonth'];

/** How solid the fills are (artboard `3b`): light enough to read the lower band through. */
const ASSETS_FILL = 0.22;
const LIABILITIES_FILL = 0.26;

type Series = LineSeriesOption[];

/** `1 200`, grouped as the rest of the page writes its figures. */
function grouped(value: number): string {
  return value.toLocaleString('en-US', { maximumFractionDigits: 0 }).replace(/,/g, ' ');
}

function series(
  name: string,
  data: number[],
  colour: string,
  ink: string,
  fill: number,
  end: ((value: number) => string) | null,
  /** Above the line, or hanging under it as 3b draws the assets' label. */
  above: boolean,
): LineSeriesOption {
  return {
    name,
    type: 'line',
    stack: 'total',
    data,
    smooth: true,
    // Artboard `3b` draws a clean line; a dot on each of thirteen months is noise.
    showSymbol: false,
    lineStyle: { color: colour, width: 2.5 },
    itemStyle: { color: colour },
    areaStyle: { color: colour, opacity: fill },
    // Each line says what it ends at, so that nobody has to hover to find out.
    // Inside the plot, right-aligned over the line's end (artboard `3b`), so the plot
    // keeps the card's width.
    endLabel: {
      show: end !== null,
      align: 'right',
      verticalAlign: above ? 'bottom' : 'top',
      offset: [-16, above ? -6 : 6],
      formatter: ({ value }) => end?.(Number(value)) ?? '',
      color: ink,
      fontFamily: MONO,
      fontSize: 10,
    },
  };
}

/** The two bands: the assets, and the liabilities stacked on them. */
function sides(history: readonly Month[], colours: ChartColours, narrow: boolean): Series {
  return [
    series(
      t('net_worth.assets'),
      history.map((m) => Number(m.total_assets)),
      colours.income,
      colours.incomeInk,
      ASSETS_FILL,
      narrow ? null : (value) => t('net_worth.chart_end_assets', { amount: grouped(value) }),
      false,
    ),
    series(
      t('net_worth.chart_liabilities_stacked'),
      history.map((m) => Number(m.total_liabilities)),
      colours.expense,
      colours.expenseInk,
      LIABILITIES_FILL,
      narrow ? null : (value) => t('net_worth.chart_end_liabilities', { amount: grouped(value) }),
      true,
    ),
  ];
}

/**
 * `narrow`: on a phone the two end labels would cover the line; the tooltip says
 * the same.
 */
export function netWorthChartOption(
  history: readonly Month[],
  colours: ChartColours,
  narrow = false,
): ChartOption {
  const last = history.length - 1;
  const labels = history.map((m, at) => monthLabel(m.year, m.month, at === 0 || at === last));
  return {
    textStyle: { fontFamily: BODY },
    tooltip: {
      trigger: 'axis',
      renderMode: 'richText',
      valueFormatter: (value) => grouped(Number(value)),
    },
    // The key is on the card's title line, where the reader already looks.
    grid: { left: 56, right: 24, top: 16, bottom: 34 },
    xAxis: {
      type: 'category',
      data: labels,
      boundaryGap: false,
      // Every other month, as artboard `3b` writes seven of the thirteen.
      axisLabel: { color: colours.muted, fontFamily: BODY, fontSize: 11, interval: 1 },
      axisTick: { show: false },
      axisLine: { show: true, lineStyle: { color: colours.border } },
    },
    yAxis: {
      type: 'value',
      // From zero: a floating baseline makes a steady balance sheet look like a cliff.
      min: 0,
      axisLabel: {
        color: colours.muted,
        fontFamily: MONO,
        fontSize: 10.5,
        formatter: (value: number) => (value === 0 ? '0' : `${grouped(value / 1000)}k`),
      },
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: colours.hairline } },
    },
    series: sides(history, colours, narrow),
  };
}
