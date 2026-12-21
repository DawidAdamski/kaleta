// SPDX-License-Identifier: AGPL-3.0-or-later

const figures = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** A signed amount of the API, as the page shows it, and the class that colours it. */
export function shownAmount(amount: string): { text: string; colour: string } {
  return {
    text: figures.format(Number(amount)),
    colour: amount.startsWith('-') ? 'k-amount--out' : 'k-amount--in',
  };
}
