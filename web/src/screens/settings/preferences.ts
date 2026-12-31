// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * Saving a preference of the General, Appearance and Features tabs.
 *
 * One `PATCH /api/v1/session` per change, then the session is read again: what the
 * server kept (a rounded threshold, a tolerance in two places) is what the page
 * shows, and the other screens read the new values when they open. Only the
 * language reloads the page: every text of the shell is in it.
 */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../api/client';
import { reload } from '../../browser';
import { useFieldErrors } from '../../components/fieldErrors';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';

export type PreferencesUpdate = components['schemas']['DisplayPreferencesUpdate'];
export type PreferenceField = keyof PreferencesUpdate & string;

/**
 * `fields`: those the caller shows an input for, so that a refusal of one shows
 * there; a refusal of another is a toast.
 */
export function usePreferences(fields: readonly PreferenceField[] = []) {
  const store = useSessionStore();
  const session = computed(() => store.current());
  const open = ref(true);
  const { clear, errorProps } = useFieldErrors(fields, open);

  async function save(body: PreferencesUpdate): Promise<boolean> {
    clear((name) => name in body);
    const { response } = await api.PATCH('/api/v1/session', { body });
    if (!response.ok) return false;
    if (typeof body.language === 'string') {
      reload();
      return true;
    }
    const { data } = await api.GET('/api/v1/session');
    if (data !== undefined) store.replace(data);
    Notify.create({ type: 'positive', message: t('settings.saved') });
    return true;
  }

  /** A field back at what the server keeps has nothing left to complain about. */
  function forget(field: PreferenceField): void {
    clear((name) => name === field);
  }

  return { session, save, forget, errorProps };
}

/** A whole number typed into a field, or `null` while it is not one. */
export function wholeNumber(value: string | number | null): number | null {
  if (value === null || value === '') return null;
  const number = Number(value);
  return Number.isInteger(number) ? number : null;
}
