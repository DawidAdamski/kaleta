// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';
import { newPassphraseProblem } from '../src/screens/settings/security/passphraseForm';

test('a new passphrase under twelve characters stands at its field', () => {
  expect(newPassphraseProblem('too short', 'too short')).toEqual({
    field: 'new_passphrase',
    key: 'unlock.passphrase_too_short',
    params: { count: 12 },
  });
});

test('two different entries stand at the confirmation', () => {
  expect(newPassphraseProblem('the changed passphrase', 'the changed passphrasf')).toEqual({
    field: 'confirm_passphrase',
    key: 'unlock.passphrase_mismatch',
  });
});

test('a long passphrase typed twice the same is fine', () => {
  expect(newPassphraseProblem('the changed passphrase', 'the changed passphrase')).toBeNull();
});
