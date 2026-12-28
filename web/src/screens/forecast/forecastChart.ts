// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The forecast chart's options: `views/components/forecast_chart.py`, drawn by the
 * same library. Every value comes from `POST /forecast/view`, or from
 * `POST /forecast/simulation` for the what-if panel; numbers are only turned into
 * positions here, never added up.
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
import { signedFiguresText } from '../../money';

/** What the chart draws, of the Forecast page's answer or of the what-if panel's. */
export type ChartAnswer = Pick<
  components['schemas']['ForecastViewResponse'],
  'points' | 'baseline' | 'scenarios' | 'today'
>;
type View = ChartAnswer;
type Point = components['schemas']['ForecastPointResponse'];
type Series = LineSeriesOption[];
type Pair = [string, number];
type MarkLineData = NonNullable<NonNullable<LineSeriesOption['markLine']>['data']>;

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
      // A pale wash behind the lines (artboard `3a`); the legend's swatch is solid.
      areaStyle: { color: colours.band, opacity: 0.55 },
      // Its value is the band's height, not a balance.
      tooltip: { show: false },
      ...hidden,
    },
  ];
}

/** `Bonus roczny +6 000`: what a pin says, in whole złoty. */
function pinText(label: string, amount: string): string {
  return `${label} ${signedFiguresText(String(Math.round(Number(amount)))).replace(/\.00$/, '')}`;
}

/** Today: an ink line, dashed 3 3, its name in bold beside the top. */
function todayLine(view: View, colours: ChartColours): MarkLineData[number] {
  return {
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
  };
}

/**
 * "Today", and for each what-if that moved the line (artboard `3a`): a hollow ring
 * on the line, a solid drop to the axis and its name with the amount beside it,
 * left of the ring for the first, right for the next, so that two close ones do
 * not write over each other.
 */
function marks(
  view: View,
  colours: ChartColours,
  floor: number,
): Pick<LineSeriesOption, 'markLine' | 'markPoint'> {
  // Exact, as on the server: a what-if whose date is no forecast day moved nothing,
  // and draws nothing; its chip still says it is there.
  const moved = view.scenarios.flatMap((scenario) =>
    scenario.pin_value === null ? [] : [{ ...scenario, at: Number(scenario.pin_value) }],
  );
  const lines: MarkLineData = [
    todayLine(view, colours),
    ...moved.map((scenario): MarkLineData[number] => [
      {
        coord: [scenario.date, scenario.at] as [string, number],
        lineStyle: { color: colours.accent, width: 1, type: 'solid' as const },
        label: { show: false },
      },
      { coord: [scenario.date, floor] as [string, number] },
    ]),
  ];
  const pins = moved.map((scenario, index) => ({
    coord: [scenario.date, scenario.at],
    name: scenario.label,
    label: {
      show: true,
      formatter: pinText(scenario.label, scenario.amount),
      position: index % 2 === 0 ? ('left' as const) : ('right' as const),
      distance: 8,
      color: colours.warm,
      backgroundColor: colours.surface,
      padding: [2, 4],
      fontFamily: BODY,
      fontSize: 11,
    },
  }));
  return {
    markLine: {
      symbol: 'none',
      silent: true,
      lineStyle: { color: colours.hairline, type: 'dashed' as const },
      data: lines,
    },
    markPoint: {
      symbol: 'circle',
      symbolSize: 8,
      silent: true,
      itemStyle: { color: colours.surface, borderColor: colours.accent, borderWidth: 2.5 },
      data: pins,
    },
  };
}

/** The y axis's ends and step: about four steps of 1, 2, 2.5 or 5 times a power of ten. */
export interface ValueAxis {
  readonly min: number;
  readonly max: number;
  readonly interval: number;
}

export function valueAxis(low: number, high: number): ValueAxis {
  // A flat line sits in the middle, a step above and below it.
  const flat = Math.max(Math.abs(low) / 10, 1);
  const [from, to] = high > low ? [low, high] : [low - flat, high + flat];
  const raw = (to - from) / 4;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((n) => n * magnitude >= raw) ?? 10;
  const interval = step * magnitude;
  return {
    min: Math.floor(from / interval) * interval,
    max: Math.ceil(to / interval) * interval,
    interval,
  };
}

/**
 * Fitted to what is drawn, not to zero: the movement is what the chart is for.
 * Set here, not left to ECharts, so that a what-if's drop line ends on the axis.
 */
function axisOf(view: View): ValueAxis {
  const values = [
    ...view.points.flatMap((p) =>
      p.is_forecast ? [p.value, p.lower, p.upper].map(Number) : [Number(p.value)],
    ),
    ...view.baseline.map((p) => Number(p.value)),
  ];
  if (values.length === 0) return valueAxis(0, 0);
  return valueAxis(Math.min(...values), Math.max(...values));
}

function lines(view: View, colours: ChartColours, floor: number): Series {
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
      ...marks(view, colours, floor),
    },
  ];
  // The Baseline line (and its key) is drawn only when the server sends one: it is the
  // forecast without the chosen preset, so with the Baseline preset itself, or under the
  // naive model, there is nothing to compare and no key (artboard `3a` draws a preset).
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
  const values = axisOf(view);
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
      ...values,
      axisLabel: { fontFamily: MONO, fontSize: 10.5, color: colours.muted, formatter: axisValue },
      ...axis,
    },
    series: lines(view, colours, values.min),
  };
}
