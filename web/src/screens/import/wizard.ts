// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * Which step of the import wizard is on screen, and how the reader moves.
 *
 * Two answers that differ: where the *work* is (the step the active file waits
 * on, from the API's readiness) and where the *reader* is (the step on screen,
 * behind the work whenever they walked back). One rule ties them: the reader
 * may stand on any step the file has, up to the work's; Continue moves forward
 * while a finished step is in front of them.
 */
import type { MessageKey } from '../../i18n';

export const STEP_FORMAT = 1;
export const STEP_UPLOAD = 2;
export const STEP_MAPPING = 3;
export const STEP_SETTINGS = 4;
export const STEP_PREVIEW = 5;
export const STEP_CONFIRM = 6;

export const ALL_STEPS: readonly number[] = [
  STEP_FORMAT,
  STEP_UPLOAD,
  STEP_MAPPING,
  STEP_SETTINGS,
  STEP_PREVIEW,
  STEP_CONFIRM,
];

export const STEP_LABEL_KEYS: Readonly<Record<number, MessageKey>> = {
  [STEP_FORMAT]: 'import.step_format',
  [STEP_UPLOAD]: 'import.step_upload',
  [STEP_MAPPING]: 'import.step_mapping',
  [STEP_SETTINGS]: 'import.step_settings',
  [STEP_PREVIEW]: 'import.step_preview',
  [STEP_CONFIRM]: 'import.step_confirm',
};

/** The API's stage of a file, as the step the line draws. */
export const STAGE_STEPS: Readonly<Record<string, number>> = {
  upload: STEP_UPLOAD,
  mapping: STEP_MAPPING,
  settings: STEP_SETTINGS,
  preview: STEP_PREVIEW,
  confirm: STEP_CONFIRM,
};

/** The steps a file has: a bank profile maps its own columns, so it has no mapping step. */
export function stepsFor(hasMappingStep: boolean): readonly number[] {
  return hasMappingStep ? ALL_STEPS : ALL_STEPS.filter((step) => step !== STEP_MAPPING);
}

export function nextStep(viewed: number, steps: readonly number[]): number {
  return steps.find((step) => step > viewed) ?? viewed;
}

export function prevStep(viewed: number, steps: readonly number[]): number {
  return [...steps].reverse().find((step) => step < viewed) ?? viewed;
}

/**
 * Keep the reader on a step that exists and that the work has reached. The
 * nearest allowed step forward wins: a file switched to a bank profile under a
 * reader on Mapping lands them on Settings, not back on Upload.
 */
export function clampViewed(viewed: number, reachable: number, steps: readonly number[]): number {
  const allowed = steps.filter((step) => step <= reachable);
  if (allowed.length === 0) return steps[0] ?? STEP_FORMAT;
  if (allowed.includes(viewed)) return viewed;
  const later = allowed.find((step) => step > viewed);
  if (later !== undefined) return later;
  return [...allowed].reverse().find((step) => step < viewed) ?? (allowed[0] as number);
}

/** Is there a finished step in front of the reader? */
export function canContinue(viewed: number, reachable: number, steps: readonly number[]): boolean {
  return viewed < reachable && nextStep(viewed, steps) !== viewed;
}
