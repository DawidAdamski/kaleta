// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the mapping step (artboard `2d`) names a column and shows a sample cell. */
import { t } from '../../i18n';

/** A cell longer than this is cut; the whole of it is on hover. */
export const CELL_CHARS = 32;

/** "1: Data": the sample and the pickers name a column the same way, a blank header too. */
export function columnLabel(index: number, header: string): string {
  const name = header.trim() || t('import.mapping_empty_header', { index: index + 1 });
  return `${index + 1}: ${name}`;
}

/** One sample cell: the whole value, and what fits in `CELL_CHARS`. */
export function sampleCell(value: string | undefined): { whole: string; shown: string } {
  const whole = (value ?? '').trim();
  const shown = whole.length <= CELL_CHARS ? whole : `${whole.slice(0, CELL_CHARS - 1)}…`;
  return { whole, shown };
}
