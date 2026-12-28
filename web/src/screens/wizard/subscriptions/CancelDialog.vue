<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Cancels a subscription as of a day: today, or later, which only schedules it. */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../../api/client';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

const props = defineProps<{ sub: components['schemas']['SubscriptionPanelItem'] | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const day = ref('');
const missing = ref(false);

/** Today in this browser, as `<input type="date">` writes a day. */
function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const date = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${date}`;
}

function reset(): void {
  day.value = today();
  missing.value = false;
}

async function save(): Promise<boolean> {
  const sub = props.sub;
  if (sub === null) return true;
  // The day is the member's to give: an empty field would mean today without saying so.
  missing.value = day.value === '';
  if (missing.value) return false;
  const { response } = await api.POST('/api/v1/subscriptions/{sub_id}/cancel', {
    params: { path: { sub_id: sub.id }, query: { effective_on: day.value } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('subscriptions.cancelled') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('subscriptions.cancel_dialog_title')"
    :save="save"
    :width="440"
    :action="{ label: t('subscriptions.cancel_dialog_confirm'), icon: 'event_busy' }"
    @reset="reset"
  >
    <q-input
      v-model="day"
      type="date"
      stack-label
      clearable
      :label="t('subscriptions.cancel_dialog_date')"
      :error="missing ? true : null"
      :error-message="t('subscriptions.cancel_dialog_date_required')"
      @clear="day = ''"
    />
    <div class="spa-text-body k-muted">{{ t('subscriptions.cancel_dialog_hint') }}</div>
  </form-dialog>
</template>
