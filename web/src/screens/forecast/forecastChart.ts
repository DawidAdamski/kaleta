// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The forecast chart's options: `views/components/forecast_chart.py`, drawn by the
 * same library. Every value comes from `POST /forecast/view`; numbers are only
 * turned into positions here, never added up.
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

type View = components['schemas']['ForecastViewResponse'];
type Point = components['schemas']['ForecastPointResponse'];
type Series = LineSeriesOption[];
type Pair = [string, number];

const at = (point: Point, value: string): Pair => [point.date, Number(value)];

/** `12 345` on the axis: the currency is on the card, not on every gridline. */
function axisValue(value: number): string {
  return value.toLocaleString('en-US').replace(/,/g, ' ');
}

/** A calendar day as ECharts reads `YYYY-MM-DD`: local midnight. */
function localDay(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number);
  return new Date(year ?? 0, (month ?? 1) - 1, day ?? 1);
}

function isoDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

/** Steps in days between two dates on the axis: the first that leaves at most six. */
const STEPS = [7, 14, 30, 60, 90, 180, 365];
const MOST_LABELS = 6;
const DAY_MS = 86_400_000;

/**
 * The dates the axis names: today, and from it the same step back to the first
 * point and on to the last, so today always has its label.
 */
export function axisDays(first: string, today: string, last: string): string[] {
  const start = localDay(first).getTime();
  const end = localDay(last).getTime();
  const origin = localDay(today);
  const span = Math.max(1, Math.round((end - start) / DAY_MS));
  const step = STEPS.find((days) => span / days <= MOST_LABELS) ?? 365;
  const days: string[] = [];
  for (let back = 0; ; back += step) {
    const at = new Date(origin.getFullYear(), origin.getMonth(), origin.getDate() - back);
    if (at.getTime() < start) break;
    days.unshift(isoDay(at));
  }
  for (let on = step; ; on += step) {
    const at = new Date(origin.getFullYear(), origin.getMonth(), origin.getDate() + on);
    if (at.getTime() > end) break;
    days.push(isoDay(at));
  }
  return days;
}

/** `10.09`, as the page writes its days; today's in ink and bold. */
function dayLabel(today: string): (value: number) => string {
  return (value) => {
    const date = new Date(value);
    const text = `${String(date.getDate()).padStart(2, '0')}.${String(date.getMonth() + 1).padStart(2, '0')}`;
    return isoDay(date) === today ? `{today|${text}}` : text;
  };
}

/** The band: its height stacked on its floor, so it surrounds the prediction. */
function band(forecast: Point[], colours: ChartColours): Series {
  const hidden = { lineStyle: { opacity: 0 }, showSymbol: false, silent: true, z: 1 };
  return [
    {
      type: 'line',
      data: forecast.map((p) => at(p, p.lower)),
      stack: 'confidence',
      tooltip: { show: false },
      ...hidden,
    },
    {
      type: 'line',
      data: forecast.map((p) => at(p, p.spread)),
      stack: 'confidence',
      areaStyle: { color: colours.band, opacity: 1 },
      // Its value is the band's height, not a balance.
      tooltip: { show: false },
      ...hidden,
    },
  ];
}

/** "Today", and a dotted line with a pin for each what-if. */
function marks(view: View, colours: ChartColours) {
  const lines = [
    {
      xAxis: view.today,
      name: t('forecast.today'),
      lineStyle: { color: colours.ink, width: 1, type: [3, 3] },
      label: {
        formatter: t('forecast.today'),
        // Beside the line's top, as the artboard writes it, not rotated along it.
        position: 'end' as const,
        align: 'left' as const,
        verticalAlign: 'top' as const,
        distance: [0, -4],
        padding: [0, 0, 0, 6],
        color: colours.ink,
        fontFamily: BODY,
        fontSize: 11,
        fontWeight: 600,
      },
    },
    ...view.scenarios.map((scenario) => ({
      xAxis: scenario.date,
      name: scenario.label,
      label: { formatter: scenario.label, color: colours.accent },
      lineStyle: { color: colours.accent, type: 'dotted' as const },
    })),
  ];
  // Exact, as on the server: a what-if whose date is no forecast day moved nothing.
  const pins = view.scenarios.flatMap((scenario) =>
    scenario.pin_value === null
      ? []
      : [{ coord: [scenario.date, Number(scenario.pin_value)], name: scenario.label }],
  );
  return {
    markLine: {
      symbol: 'none',
      silent: true,
      lineStyle: { color: colours.hairline, type: 'dashed' as const },
      data: lines,
    },
    markPoint: {
      symbol: 'pin',
      symbolSize: 34,
      itemStyle: { color: colours.accent },
      label: { show: false },
      data: pins,
    },
  };
}

function lines(view: View, colours: ChartColours): Series {
  const history = view.points.filter((point) => !point.is_forecast);
  const forecast = view.points.filter((point) => point.is_forecast);
  const last = history.at(-1);
  // The prediction starts where the history stops, so the two lines meet.
  const start = last ? [at(last, last.value)] : [];
  const series: Series = [
    ...band(forecast, colours),
    {
      name: t('forecast.actual'),
      type: 'line',
      data: history.map((p) => at(p, p.value)),
      itemStyle: { color: colours.ink },
      lineStyle: { width: 2 },
      showSymbol: false,
      z: 3,
    },
    {
      name: t('forecast.predicted'),
      type: 'line',
      data: [...start, ...forecast.map((p) => at(p, p.value))],
      itemStyle: { color: colours.accent },
      lineStyle: { width: 2, type: 'dashed' },
      showSymbol: false,
      z: 3,
      ...marks(view, colours),
    },
  ];
  if (view.baseline.length > 0) {
    series.push({
      name: t('forecast.baseline_reference'),
      type: 'line',
      data: view.baseline.map((p) => at(p, p.value)),
      itemStyle: { color: colours.muted },
      lineStyle: { width: 1, type: 'dotted', color: colours.muted },
      showSymbol: false,
      z: 2,
    });
  }
  return series;
}

function days(view: View): string[] {
  const first = view.points[0];
  const last = view.points.at(-1);
  return first === undefined || last === undefined
    ? []
    : axisDays(first.date, view.today, last.date);
}

export function forecastChartOption(view: View, colours: ChartColours): ChartOption {
  const axis = {
    axisLine: { lineStyle: { color: colours.hairline } },
    splitLine: { lineStyle: { color: colours.hairline } },
  };
  return {
    animation: false,
    // On the canvas, not as HTML: the page's policy allows no style attributes.
    tooltip: {
      trigger: 'axis',
      renderMode: 'richText',
      valueFormatter: (value) => axisValue(Number(value)),
    },
    grid: { left: 8, right: 16, top: 26, bottom: 8, containLabel: true },
    xAxis: {
      type: 'time',
      axisLabel: {
        fontFamily: BODY,
        fontSize: 11,
        color: colours.muted,
        customValues: days(view),
        formatter: dayLabel(view.today),
        rich: { today: { color: colours.ink, fontWeight: 600 } },
      },
      axisTick: { show: false },
      ...axis,
    },
    yAxis: {
      type: 'value',
      // Fitted to the balance, not to zero: the movement is what the chart is for.
      scale: true,
      axisLabel: { fontFamily: MONO, fontSize: 10.5, color: colours.muted, formatter: axisValue },
      ...axis,
    },
    series: lines(view, colours),
  };
}
