// SPDX-License-Identifier: AGPL-3.0-or-later
import { afterEach } from 'vitest';

// Quasar slides a fold open with Element.animate when the browser knows
// calc-size(). happy-dom claims to know every feature, and then rejects the
// promise of an animation that a test leaves unfinished, which fails the run.
// Without calc-size Quasar uses a transition. `CSS` is a new object on every
// read, hence the prototype.
Object.getPrototypeOf(CSS).supports = (_property: string, value = '') =>
  !value.startsWith('calc-size');

afterEach(() => {
  document.body.innerHTML = '';
});
