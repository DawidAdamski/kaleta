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
      label: { formatter: t('forecast.today'), color: colours.muted },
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
      axisLabel: { fontFamily: BODY, fontSize: 11.5, color: colours.muted },
      ...axis,
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontFamily: MONO, fontSize: 10.5, color: colours.muted, formatter: axisValue },
      ...axis,
    },
    series: lines(view, colours),
  };
}
