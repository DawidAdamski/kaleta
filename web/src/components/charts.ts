// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The one chart library of the SPA: ECharts, as the NiceGUI pages use it, with only
 * the parts a screen needs registered. A screen that needs another kind of chart
 * registers it here.
 */
import {
  BarChart,
  LineChart,
  PieChart,
  SankeyChart,
  type BarSeriesOption,
  type LineSeriesOption,
  type PieSeriesOption,
  type SankeySeriesOption,
} from 'echarts/charts';
import {
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  type GridComponentOption,
  type LegendComponentOption,
  type MarkLineComponentOption,
  type MarkPointComponentOption,
  type TooltipComponentOption,
} from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  SankeyChart,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  CanvasRenderer,
]);

export { echarts };
export type { BarSeriesOption, LineSeriesOption, PieSeriesOption, SankeySeriesOption };

export type ChartOption = echarts.ComposeOption<
  | BarSeriesOption
  | LineSeriesOption
  | PieSeriesOption
  | SankeySeriesOption
  | GridComponentOption
  | LegendComponentOption
  | MarkLineComponentOption
  | MarkPointComponentOption
  | TooltipComponentOption
>;

/** The theme's colours (generated/theme.css), as a canvas needs them: values, not names. */
export interface ChartColours {
  readonly ink: string;
  readonly muted: string;
  readonly accent: string;
  /** The lighter accent the artboards draw a line or a bar in (`--k-accent-light`). */
  readonly accentLight: string;
  readonly accentText: string;
  readonly band: string;
  readonly hairline: string;
  readonly surface: string;
  readonly border: string;
  readonly neutralBar: string;
  readonly income: string;
  readonly expense: string;
  /** Deeper income and expense inks, for words written beside their lines. */
  readonly incomeInk: string;
  readonly expenseInk: string;
  /** Deep accent ink, for words written on the chart (`k-warm-accent`). */
  readonly warm: string;
}

export function themeColours(element: Element): ChartColours {
  const style = getComputedStyle(element);
  const read = (name: string): string => style.getPropertyValue(name).trim();
  return {
    ink: read('--k-ink'),
    muted: read('--k-muted'),
    accent: read('--k-accent'),
    accentLight: read('--k-accent-light'),
    accentText: read('--k-accent-text'),
    band: read('--k-band'),
    hairline: read('--k-hairline'),
    surface: read('--k-surface'),
    border: read('--k-border'),
    neutralBar: read('--k-neutral-bar'),
    income: read('--k-income'),
    expense: read('--k-expense'),
    incomeInk: read('--k-income-ink'),
    expenseInk: read('--k-error-ink'),
    warm: read('--k-banner-btn-ink'),
  };
}

/** The type of the axes, as `chart_utils.py` sets it. */
export const MONO = 'IBM Plex Mono, ui-monospace, monospace';
export const BODY = 'Libre Franklin, system-ui, sans-serif';
