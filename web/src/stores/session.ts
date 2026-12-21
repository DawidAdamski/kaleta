// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineStore } from 'pinia';
import { shallowRef } from 'vue';
import type { Session } from '../api/session';

/** The signed-in member, as `GET /api/v1/session` last described them. */
export const useSessionStore = defineStore('session', () => {
  const session = shallowRef<Session | null>(null);

  function replace(next: Session): void {
    session.value = next;
  }

  /** The session, on a page that is only ever shown with one. */
  function current(): Session {
    if (session.value === null) throw new Error('The session is not loaded');
    return session.value;
  }

  return { session, replace, current };
});
