// SPDX-License-Identifier: AGPL-3.0-or-later
/** The shapes a report hands to the frame's parts (`ReportFigure`, `ReportTable`). */

/** The colour of a figure's or a table's icon: money in, money out, a warning, or neither. */
export type FigureTone = 'in' | 'out' | 'warn' | 'neutral' | 'accent';

export interface ReportColumn {
  readonly key: string;
  readonly label: string;
  /** A column of figures: on the right, in mono, on one line. */
  readonly figures?: boolean;
  /** A short text that stays on one line, such as a date. */
  readonly nowrap?: boolean;
}

export interface ReportRow {
  readonly id: string | number;
  /** Each column's text, by `key`, as the report wrote it. */
  readonly cells: Readonly<Record<string, string>>;
}

/** The theme's class for a tone. */
export function toneClass(tone: FigureTone): string {
  return tone === 'accent' ? 'k-accent-text' : `k-amount--${tone}`;
}
