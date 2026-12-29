// SPDX-License-Identifier: AGPL-3.0-or-later
import { afterEach, expect, test, vi } from 'vitest';
import { holdForSignOut, leave } from '../src/browser';

const assign = vi.fn();

afterEach(() => {
  holdForSignOut(false);
  assign.mockReset();
  vi.unstubAllGlobals();
});

function watchLocation(): void {
  vi.stubGlobal('location', { ...window.location, assign });
}

test('a page leaves for where it is sent', () => {
  watchLocation();
  leave('/login?redirect_to=%2F');
  expect(assign).toHaveBeenCalledExactlyOnceWith('/login?redirect_to=%2F');
});

test('while signing out, a refused request does not send the member elsewhere', () => {
  watchLocation();
  holdForSignOut(true);
  leave('/login?redirect_to=%2F');
  leave('/unlock?redirect_to=%2F');
  leave('/login');
  expect(assign).toHaveBeenCalledExactlyOnceWith('/login');
});

test('a sign-out that failed lets the page leave again as before', () => {
  watchLocation();
  holdForSignOut(true);
  holdForSignOut(false);
  leave('/login?redirect_to=%2F');
  expect(assign).toHaveBeenCalledExactlyOnceWith('/login?redirect_to=%2F');
});
