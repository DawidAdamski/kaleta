// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * A report as a CSV file, written in the browser from what the page shows, as the
 * NiceGUI pages wrote it in Python: UTF-8 with a byte-order mark, so that a
 * spreadsheet reads Polish letters, and amounts as the API sends them (`1234.50`).
 *
 * The file is a `data:` address. The page's policy blocks `blob:`.
 */

export interface CsvFile {
  /** `income_statement_2026_03.csv` */
  readonly name: string;
  readonly header: readonly string[];
  readonly rows: readonly (readonly string[])[];
}

/** A cell in quotes when it holds a comma, a quote or a line break, as Python's `csv` does. */
function cell(value: string): string {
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
