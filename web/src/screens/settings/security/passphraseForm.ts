// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * What the page checks about a new data passphrase before it is sent. The API
 * checks the length again (and whether it is the login password); that the two
 * entries match is the page's business alone.
 */
import { passphraseMinLength } from '../../../generated/shared';
import type { MessageKey } from '../../../i18n';

export interface PassphraseProblem {
  readonly field: 'new_passphrase' | 'confirm_passphrase';
  readonly key: MessageKey;
  readonly params?: Readonly<Record<string, number>>;
}

export function newPassphraseProblem(
  passphrase: string,
  confirm: string,
): PassphraseProblem | null {
  if (passphrase.length < passphraseMinLength) {
    return {
      field: 'new_passphrase',
      key: 'unlock.passphrase_too_short',
      params: { count: passphraseMinLength },
    };
  }
  if (passphrase !== confirm)
    return { field: 'confirm_passphrase', key: 'unlock.passphrase_mismatch' };
  return null;
}

/** What a downloaded recovery code file says. */
export function recoveryFile(text: string): Blob {
  return new Blob([`${text}\n`], { type: 'text/plain;charset=utf-8' });
}
