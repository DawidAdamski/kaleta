// SPDX-License-Identifier: AGPL-3.0-or-later
import { Notify } from 'quasar';
import { UNREACHABLE, type ApiFailure } from './api/session';
import { t } from './i18n';
import { useShellStore } from './stores/shell';

/** The one place a failed call becomes a toast. With an event id it stays, and can be reported. */
export function reportFailure(failure: ApiFailure): void {
  const message = failure.code === UNREACHABLE ? t('common.load_failed') : failure.message;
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
