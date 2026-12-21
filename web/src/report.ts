// SPDX-License-Identifier: AGPL-3.0-or-later
import { Notify } from 'quasar';
import { UNREACHABLE, type ApiFailure } from './api/session';
import { claimedByForm } from './components/fieldErrors';
import { t, translated } from './i18n';
import { useShellStore } from './stores/shell';

/** In the member's language when the API names a translation, else its English message. */
export function failureText(failure: ApiFailure): string {
  if (failure.code === UNREACHABLE) return t('common.load_failed');
  const { messageKey, params, message } = failure;
  return (messageKey === undefined ? undefined : translated(messageKey, params)) ?? message;
}

/**
 * The one place a failed call is shown: at its field when an open form has that
 * field, else as a toast. With an event id it stays, and can be reported.
 */
export function reportFailure(failure: ApiFailure): void {
  const message = failureText(failure);
  if (claimedByForm(failure.field, message)) return;
  const { eventId } = failure;
  if (eventId === undefined) {
    Notify.create({ type: 'negative', message });
    return;
  }
  const shell = useShellStore();
  shell.rememberEvent(eventId);
  Notify.create({
    type: 'negative',
    message,
    caption: t('bugreport.event_id_label', { event_id: eventId }),
    timeout: 0,
    actions: [
      {
        label: t('bugreport.report_action'),
        color: 'white',
        handler: () => {
          shell.reportOpen = true;
        },
      },
      { icon: 'close', color: 'white', 'aria-label': t('common.close') },
    ],
  });
}
