// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The builder's charts, as `views/reports/chart_options.py` drew them: a line, a
 * pie or a donut of one dimension; stacked bars or a line per row of a pivot; a
 * moving average as a dashed line in its series' own hue. Bars of one dimension and
 * tables are drawn as HTML, not here.
 */
import type {
  BarSeriesOption,
  ChartColours,
  ChartOption,
  LineSeriesOption,
} from '../../../components/charts';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { plotted, themed, TOOLTIP, VALUE_LABEL } from '../reportChart';
import { labelText, type ChartType, type Window } from './builderText';

type Rows = components['schemas']['ReportRowsResult'];
type Pivot = components['schemas']['ReportPivotResult'];

/** A point that does not exist (a window not yet full) is a gap, not a zero. */
function point(amount: string | null | undefined): number | null {
  return amount === null || amount === undefined ? null : plotted(amount);
}

function palette(colours: ChartColours): string[] {
  return [colours.ink, colours.accent, colours.income, colours.expense, colours.neutralBar];
}

/** Twelve months under a chart wrap onto a second line rather than hide behind arrows. */
function rotation(count: number): number {
  return count > 6 ? 30 : 0;
}

function movingAverage(
  name: string | null,
  values: (number | null)[],
  colour: string,
  window: Window,
): LineSeriesOption {
  return {
    type: 'line',
    name: [name, t('reports.col_moving_avg', { window })].filter(Boolean).join(' · '),
    data: values,
    smooth: true,
    symbol: 'none',
    color: colour,
    lineStyle: { type: 'dashed', width: 2, color: colour },
  };
}

function pieOption(result: Rows, chart: ChartType, colours: ChartColours): ChartOption {
  return themed(
    {
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)', ...TOOLTIP },
      legend: { type: 'scroll', orient: 'horizontal', left: 'center', bottom: 0 },
      series: [
        {
          type: 'pie',
          radius: chart === 'donut' ? ['42%', '70%'] : '66%',
          center: ['50%', '45%'],
          label: { color: colours.muted },
          data: result.rows.map((row) => ({
            name: labelText(row.label),
            value: plotted(row.value),
          })),
        },
      ],
    },
    colours,
  );
}

function lineOption(result: Rows, window: Window, colours: ChartColours): ChartOption {
  const [colour = colours.ink] = palette(colours);
  const labels = result.rows.map((row) => labelText(row.label));
  const series: LineSeriesOption[] = [
    {
      type: 'line',
      data: result.rows.map((row) => plotted(row.value)),
      smooth: true,
      symbol: 'circle',
      symbolSize: 5,
      color: colour,
      lineStyle: { type: 'solid', color: colour },
    },
  ];
  if (result.rows.some((row) => row.moving_avg !== null && row.moving_avg !== undefined)) {
    series.push(
      movingAverage(
        null,
        result.rows.map((row) => point(row.moving_avg)),
        colour,
        window,
      ),
    );
  }
  return themed(
    {
      tooltip: { trigger: 'axis', ...TOOLTIP },
      grid: { containLabel: true, left: '3%', right: '6%', bottom: '8%', top: '8%' },
      xAxis: { type: 'category', data: labels, axisLabel: { rotate: rotation(labels.length) } },
      yAxis: { type: 'value', axisLabel: VALUE_LABEL },
      series,
    },
    colours,
  );
}

/** Rows on the axis and a segment per series value: what each row is made of. */
function stackedOption(result: Pivot, colours: ChartColours): ChartOption {
  const labels = result.rows.map((row) => labelText(row.label));
  const series: BarSeriesOption[] = result.series.map((label, index) => ({
    type: 'bar',
    stack: 'total',
    name: labelText(label),
    data: result.rows.map((row) => point(row.cells[index]?.value)),
  }));
  return themed(
    {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...TOOLTIP },
      legend: { top: 0, left: 'center' },
      grid: { containLabel: true, left: '3%', right: '6%', bottom: '8%', top: '18%' },
      xAxis: { type: 'category', data: labels, axisLabel: { rotate: rotation(labels.length) } },
      yAxis: { type: 'value', axisLabel: VALUE_LABEL },
      series,
    },
    colours,
  );
}

/** The series on the axis and a line per row: how each row moves. */
function linesOption(result: Pivot, window: Window, colours: ChartColours): ChartOption {
  const hues = palette(colours);
  const labels = result.series.map((label) => labelText(label));
  const series = result.rows.flatMap((row, index): LineSeriesOption[] => {
    const colour = hues[index % hues.length] ?? colours.ink;
    const name = labelText(row.label);
    const line: LineSeriesOption = {
      type: 'line',
      name,
      data: row.cells.map((cell) => plotted(cell.value)),
      smooth: true,
      symbol: 'circle',
      symbolSize: 5,
      color: colour,
      lineStyle: { type: 'solid', color: colour },
    };
    const averaged = row.cells.some(
      (cell) => cell.moving_avg !== null && cell.moving_avg !== undefined,
    );
    if (!averaged) return [line];
    return [
      line,
      movingAverage(
        name,
        row.cells.map((cell) => point(cell.moving_avg)),
        colour,
        window,
      ),
    ];
  });
  return themed(
    {
      tooltip: { trigger: 'axis', ...TOOLTIP },
      legend: { top: 0, left: 'center' },
      grid: { containLabel: true, left: '3%', right: '6%', bottom: '8%', top: '18%' },
      xAxis: { type: 'category', data: labels, axisLabel: { rotate: rotation(labels.length) } },
      yAxis: { type: 'value', axisLabel: VALUE_LABEL },
      series,
    },
    colours,
  );
}

/** The options of the chart a result is drawn as, in the theme's colours. */
export function builderChartOption(
  result: Rows | Pivot,
  chart: ChartType,
  window: Window,
  colours: ChartColours,
): ChartOption {
  if (result.shape === 'pivot') {
    return chart === 'line' ? linesOption(result, window, colours) : stackedOption(result, colours);
  }
  return chart === 'line' ? lineOption(result, window, colours) : pieOption(result, chart, colours);
}
