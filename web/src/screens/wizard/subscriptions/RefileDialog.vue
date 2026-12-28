<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** After a subscription moved to another category: move its past charges there too? */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../../api/client';
import { t } from '../../../i18n';
import type { Refile } from './SubscriptionForm.vue';

const props = defineProps<{ refile: Refile | null; categoryName: string; windowDays: number }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const moving = ref(false);

/** Once: the button is still there for the second half of a double click. */
async function move(): Promise<void> {
  const refile = props.refile;
  if (refile === null || moving.value) return;
  moving.value = true;
  try {
    const { response } = await api.POST('/api/v1/subscriptions/{sub_id}/refile', {
      params: { path: { sub_id: refile.sub.id } },
      body: { category_id: refile.categoryId, window_days: props.windowDays },
    });
    if (response.ok) Notify.create({ type: 'positive', message: t('subscriptions.refiled') });
    open.value = false;
  } finally {
    moving.value = false;
  }
}

/** However it closes, the subscription itself has changed: the panel reads it again. */
function closed(): void {
  emit('changed');
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('subscriptions.refile_title')" @hide="closed">
    <q-card class="subs-refile">
      <h2 class="spa-text-heading">{{ t('subscriptions.refile_title') }}</h2>
      <div class="spa-text-body k-muted">
        {{
          t('subscriptions.refile_body', { count: refile?.charges ?? 0, category: categoryName })
        }}
      </div>
      <div class="spa-dialog-actions">
        <q-btn flat color="primary" :label="t('subscriptions.refile_skip')" @click="open = false" />
        <q-btn
          color="primary"
          icon="drive_file_move"
          :label="t('subscriptions.refile_confirm')"
          :loading="moving"
          @click="move"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.subs-refile {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 440px;
  padding: 16px;
}
</style>
