// SPDX-License-Identifier: AGPL-3.0-or-later
/** One or two letters for the header's disc: "demo" is DE, "anna.nowak" is AN. */
export function initials(userName: string): string {
  const [first, second] = userName.split(/[^\p{L}\p{N}]+/u).filter((part) => part !== '');
  if (first === undefined) return 'K';
  const letters = second === undefined ? first.slice(0, 2) : first.charAt(0) + second.charAt(0);
  return letters.toUpperCase();
}
