// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Personal Loans page writes its dates, figures and pickers, as the old page did. */
import type { components } from '../../../generated/api';
import { figuresText } from '../../../money';
import { fullDate } from '../../forecast/forecastText';

type Candidate = components['schemas']['LoanLinkCandidate'];

/** `14.09.2026`, and a dash for no date. */
export function dateText(iso: string | null | undefined): string {
  return iso ? fullDate(iso.slice(0, 10)) : '—';
}

/** One line of the transaction picker: date · amount · description · account. */
export function candidateLabel(candidate: Candidate): string {
  const parts = [dateText(candidate.date), figuresText(candidate.amount)];
  if (candidate.description) parts.push(candidate.description);
  parts.push(candidate.account_name);
  return parts.join(' · ');
}

/** The first 80 characters of a note, and an ellipsis when there was more. */
export function notesPreview(notes: string): string {
  return notes.length > 80 ? `${notes.slice(0, 80)}…` : notes;
}

/** Today in this browser, as `<input type="date">` writes a day. */
export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}
