// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * A report as a CSV file, written in the browser from what the page shows, as the
 * NiceGUI pages wrote it in Python: UTF-8 with a byte-order mark, so that a
 * spreadsheet reads Polish letters, and amounts as the API sends them (`1234.50`).
 *
 * The file is a `data:` address. The page's policy blocks `blob:`.
 *
 * Text a spreadsheet would run as a formula (starting with `=`, `+`, `-`, `@` or
 * their full-width forms) is written with a leading `'`, so it is read as text, as
 * `kaleta.core.csv_cells.SafeCsvWriter` writes the server's files (OWASP, CSV
 * injection). The check is made at the cell's start and after every `;`, tab, CR
 * and LF in it, since a Polish-locale spreadsheet splits on `;`; leading spaces and
 * quotes of a segment are looked past. The whole cell is checked too, as a
 * comma-splitting reader sees it: `-1\n&HYPERLINK(A1)` gets its `'` as well. A
 * figure (`-12.50`, `+9 240.00`, `-22%`) stays a number. The reasoning is in that
 * Python module.
 */

export interface CsvFile {
  /** `income_statement_2026_03.csv` */
  readonly name: string;
  readonly header: readonly string[];
  readonly rows: readonly (readonly string[])[];
}

/** What a reader may split a cell on: `;` (a Polish-locale spreadsheet), tab, CR, LF. */
const SEPARATOR = /([;\t\r\n])/;
/** A segment's leading spaces and quotes, then the rest. */
const LEAD = /^([ "]*)(.*)$/s;
const FORMULA_START = /^[=+\-@\uff1d\uff0b\uff0d\uff20]/;
/** A sign, digits grouped by spaces, dots or commas, and a per cent sign at most. */
const FIGURE = /^[+-]?[0-9][0-9 .,\u00a0\u202f]*%?$/;

/** Whether a reader would run `text`: a formula start, past spaces and quotes. */
function runs(text: string): boolean {
  const rest = LEAD.exec(text)?.[2] ?? text;
  return FORMULA_START.test(rest) && !FIGURE.test(rest);
}

/** `'=SUM(A1)` for `=SUM(A1)`, `2026;'=1+1` for `2026;=1+1`; figures and text stay. */
function spreadsheetSafe(value: string): string {
  // `split` with a capturing group keeps the separators at the odd places. Each
  // segment is a cell to a reader that splits on its separator; the whole value is
  // one to a reader that splits on commas, so `-1\n&A1` needs its `'` though `-1`
  // alone is a figure.
  return value
    .split(SEPARATOR)
    .map((part, i) => (i % 2 === 0 && (runs(part) || (i === 0 && runs(value))) ? `'${part}` : part))
    .join('');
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
