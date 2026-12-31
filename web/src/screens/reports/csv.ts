// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * A report as a CSV file, written in the browser from what the page shows, as the
 * NiceGUI pages wrote it in Python: UTF-8 with a byte-order mark, so that a
 * spreadsheet reads Polish letters, and amounts as the API sends them (`1234.50`).
 *
 * The file is a `data:` address. The page's policy blocks `blob:`.
 *
 * A cell a spreadsheet would run as a formula (one that starts with `=`, `+`, `-`,
 * `@`, a tab or a carriage return) is written with a leading `'`, so it is read as
 * text, as `kaleta.core.csv_cells.SafeCsvWriter` writes the server's files (OWASP,
 * CSV injection). A figure (`-12.50`, `+9 240.00`, `-22%`) stays a number.
 */

export interface CsvFile {
  /** `income_statement_2026_03.csv` */
  readonly name: string;
  readonly header: readonly string[];
  readonly rows: readonly (readonly string[])[];
}

const FORMULA_START = /^[=+\-@\t\r]/;
/** A sign, digits grouped by spaces, dots or commas, and a per cent sign at most. */
const FIGURE = /^[+-]?[0-9][0-9 .,\u00a0\u202f]*%?$/;

/** `'=SUM(A1)` for `=SUM(A1)`; a figure and plain text stay as they are. */
function spreadsheetSafe(value: string): string {
  return FORMULA_START.test(value) && !FIGURE.test(value) ? `'${value}` : value;
}

/** A cell in quotes when it holds a comma, a quote or a line break, as Python's `csv` does. */
function cell(raw: string): string {
  const value = spreadsheetSafe(raw);
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function csvText(file: CsvFile): string {
  return [file.header, ...file.rows].map((row) => row.map(cell).join(',') + '\n').join('');
}

export function csvHref(file: CsvFile): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(`\uFEFF${csvText(file)}`)}`;
}

/** `03`, as a file name writes a month. */
export function twoDigits(value: number): string {
  return String(value).padStart(2, '0');
}
