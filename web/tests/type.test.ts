// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

const components = import.meta.glob<string>('../src/{components,screens}/**/*.vue', {
  query: '?raw',
  import: 'default',
  eager: true,
});

test.each(Object.entries(components))('%s takes its type from shell.css', (_path, source) => {
  expect(source).not.toMatch(/font-(size|weight|family)|line-height|\bfont:/);
});
