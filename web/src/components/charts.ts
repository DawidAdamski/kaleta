// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The one chart library of the SPA: ECharts, as the NiceGUI pages use it, with only
 * the parts a screen needs registered. A screen that needs another kind of chart
 * registers it here.
 */
import { LineChart, type LineSeriesOption } from 'echarts/charts';
import {
  GridComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  type GridComponentOption,
  type MarkLineComponentOption,
  type MarkPointComponentOption,
  type TooltipComponentOption,
} from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([
  LineChart,
  GridComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  CanvasRenderer,
]);

export { echarts };
export type { LineSeriesOption };

export type ChartOption = echarts.ComposeOption<
  | LineSeriesOption
  | GridComponentOption
  | MarkLineComponentOption
  | MarkPointComponentOption
  | TooltipComponentOption
>;

/** The theme's colours (generated/theme.css), as a canvas needs them: values, not names. */
export interface ChartColours {
  readonly ink: string;
  readonly muted: string;
  readonly accent: string;
  readonly accentText: string;
  readonly band: string;
  readonly hairline: string;
  readonly surface: string;
}

export function themeColours(element: Element): ChartColours {
  const style = getComputedStyle(element);
  const read = (name: string): string => style.getPropertyValue(name).trim();
  return {
    ink: read('--k-ink'),
    muted: read('--k-muted'),
    accent: read('--k-accent'),
    accentText: read('--k-accent-text'),
    band: read('--k-band'),
    hairline: read('--k-hairline'),
    surface: read('--k-surface'),
  };
}

/** The type of the axes, as `chart_utils.py` sets it. */
export const MONO = 'IBM Plex Mono, ui-monospace, monospace';
export const BODY = 'Libre Franklin, system-ui, sans-serif';
