// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The buffer projection: each month's income as a bar, the salary as a dashed line,
 * and the buffer it would have left. Amounts arrive as text; they become numbers here
 * for the canvas only, never to be added up.
 */
import {
  BODY,
  MONO,
  type BarSeriesOption,
  type ChartColours,
  type ChartOption,
  type LineSeriesOption,
} from '../../../components/charts';
import { figuresText } from '../../../money';
import type { components } from '../../../generated/api';

type Point = components['schemas']['BufferPoint'];

export interface SalaryChartTexts {
  readonly income: string;
  readonly salary: string;
  readonly buffer: string;
}

function label(point: Point): string {
  return `${point.year}-${String(point.month).padStart(2, '0')}`;
}

export function salaryChartOption(
  points: readonly Point[],
  salary: string,
  texts: SalaryChartTexts,
  colours: ChartColours,
): ChartOption {
  const axis = {
    axisLine: { lineStyle: { color: colours.hairline } },
    splitLine: { lineStyle: { color: colours.hairline } },
  };
  return {
    animation: false,
    tooltip: {
      trigger: 'axis',
      renderMode: 'richText',
      valueFormatter: (value) => figuresText(Number(value).toFixed(2)),
    },
    legend: {
      top: 0,
      data: [texts.income, texts.salary, texts.buffer],
      textStyle: { fontFamily: BODY, fontSize: 12, color: colours.muted },
    },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      data: points.map(label),
      axisLabel: { fontFamily: BODY, fontSize: 11, color: colours.muted },
      axisTick: { show: false },
      ...axis,
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontFamily: MONO, fontSize: 10.5, color: colours.muted },
      ...axis,
    },
    series: series(points, salary, texts, colours),
  };
}

function series(
  points: readonly Point[],
  salary: string,
  texts: SalaryChartTexts,
  colours: ChartColours,
): (BarSeriesOption | LineSeriesOption)[] {
  return [
    {
      name: texts.income,
      type: 'bar',
      data: points.map((p) => Number(p.income)),
      itemStyle: { color: colours.income },
    },
    {
      name: texts.salary,
      type: 'line',
      data: points.map(() => Number(salary)),
      itemStyle: { color: colours.ink },
      lineStyle: { width: 2, type: 'dashed' },
      symbol: 'none',
    },
    {
      name: texts.buffer,
      type: 'line',
      data: points.map((p) => Number(p.buffer)),
      itemStyle: { color: colours.accent },
      lineStyle: { width: 2 },
      symbol: 'circle',
      symbolSize: 6,
    },
  ];
}
