// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineStore } from 'pinia';
import { shallowRef } from 'vue';
import { api } from '../api/client';
import type { Session } from '../api/session';

/** How this browser shows Kaleta: the part of the session that a page may change. */
type Look = Partial<
  Pick<Session, 'dark_mode' | 'sidebar_mini' | 'accounts_group_by' | 'accounts_collapsed'>
>;

/** The signed-in member, as `GET /api/v1/session` last described them. */
export const useSessionStore = defineStore('session', () => {
  const session = shallowRef<Session | null>(null);
  /** One write at a time, so that the last click is also the last one kept. */
  let writes: Promise<unknown> = Promise.resolve();

  function replace(next: Session): void {
    session.value = next;
  }

  /** The session, on a page that is only ever shown with one. */
  function current(): Session {
    if (session.value === null) throw new Error('The session is not loaded');
    return session.value;
  }

  /** Changed on the page at once, and kept for the next one, whichever half draws it. */
  function keep(look: Look): void {
    replace({ ...current(), ...look });
    writes = writes.then(() => api.PATCH('/api/v1/session', { body: look }));
  }

  /** The demo instance's notice, closed for the rest of this session. */
  function closeDemoBanner(): void {
    replace({ ...current(), demo_banner: false });
    writes = writes.then(() =>
      api.PATCH('/api/v1/session', { body: { demo_banner_dismissed: true } }),
    );
  }

  return { session, replace, current, keep, closeDemoBanner };
});
