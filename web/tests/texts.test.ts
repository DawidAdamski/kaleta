// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';
import { loadLanguage, t } from '../src/i18n';
import { githubIssueUrl } from '../src/shell/githubIssue';
import { initials } from '../src/shell/initials';

test('texts come from the locale files, with their parameters', async () => {
  await loadLanguage('pl');
  expect(t('nav.tags')).toBe('Tagi');
  expect(t('bugreport.event_id_label', { event_id: 'EV-1' })).toContain('EV-1');
});

test('a language that is not shipped is English', async () => {
  await loadLanguage('xx');
  expect(t('nav.tags')).toBe('Tags');
});

test.each([
  ['demo', 'DE'],
  ['anna.nowak', 'AN'],
  ['Łukasz', 'ŁU'],
  ['', 'K'],
])('the initials of %j are %s', (name, expected) => {
  expect(initials(name)).toBe(expected);
});

test('the issue link holds the summary, the ids and nothing more', () => {
  const details = {
    summary: 'x'.repeat(200),
    version: '1.2.3',
    route: '/tags',
    eventIds: ['EV-1'],
  };
  const query = new URL(githubIssueUrl(details)).searchParams;
  expect(query.get('title')).toHaveLength(120);
  expect([...query.keys()]).toEqual(['template', 'title', 'version', 'route', 'events']);
});
