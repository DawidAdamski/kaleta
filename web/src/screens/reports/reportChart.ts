// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * What every report's chart shares, as `chart_utils.apply_dark` gave it on the old
 * pages: the theme's series colours, and its muted text and hairlines on the legend
 * and the axes. A report builds its own series and passes them through `themed`.
 */
import type { ChartColours, ChartOption } from '../../components/charts';
import { BODY, MONO } from '../../components/charts';
import { figuresText } from '../../money';

type Axis = Record<string, unknown>;

function axes(value: unknown, colours: ChartColours): unknown {
  if (value === undefined) return undefined;
  const style = (axis: Axis): Axis => ({
    ...axis,
    axisLabel: { fontFamily: BODY, color: colours.muted, ...(axis.axisLabel as Axis) },
    axisLine: { lineStyle: { color: colours.border } },
    splitLine: { lineStyle: { color: colours.border } },
  });
  return Array.isArray(value) ? value.map((axis: Axis) => style(axis)) : style(value as Axis);
}

/** `option` in the theme's colours; what it names itself stays. */
export function themed(option: ChartOption, colours: ChartColours): ChartOption {
  const legend = option.legend as Axis | undefined;
  return {
    color: [colours.ink, colours.accent, colours.income, colours.expense, colours.neutralBar],
    ...option,
    ...(legend === undefined
      ? {}
      : {
          legend: { ...legend, textStyle: { color: colours.muted, ...(legend.textStyle as Axis) } },
        }),
    ...(option.xAxis === undefined ? {} : { xAxis: axes(option.xAxis, colours) }),
    ...(option.yAxis === undefined ? {} : { yAxis: axes(option.yAxis, colours) }),
  } as ChartOption;
}

/** The length of a bar or the height of a point: drawn, never added up. */
export function plotted(amount: string): number {
  return Number(amount);
}

/** A tooltip drawn on the canvas (the page's policy allows no HTML one), figures as the page writes them. */
export const TOOLTIP = {
  renderMode: 'richText',
  valueFormatter: (value: unknown) =>
    typeof value === 'number' ? figuresText(value.toFixed(2)) : '—',
} as const;

/** Figures on a value axis, as the page writes them: `1 200`, not `1,200`. */
export const VALUE_LABEL = {
  fontFamily: MONO,
  formatter: (value: number) => value.toLocaleString('en-US').replace(/,/g, ' '),
} as const;
