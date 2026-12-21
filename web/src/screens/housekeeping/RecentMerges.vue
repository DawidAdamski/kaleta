<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Payees that were merged automatically, each with a way back. */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { percent } from './percent';

type Merge = components['schemas']['PayeeAutoMergeResponse'];
const props = defineProps<{
  merges: readonly Merge[];
  /** Reads the page again; the buttons are off until it has. */
  reload: () => Promise<void>;
}>();
const undoing = ref(false);

async function undo(merge: Merge): Promise<void> {
  if (undoing.value) return;
  undoing.value = true;
  const { response } = await api.POST('/api/v1/payees/merges/{merge_id}/undo', {
    params: { path: { merge_id: merge.id } },
  });
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('housekeeping.recent_merge_undone') });
  }
  // Also after a refusal: the merge may have been undone already, or be too old.
  await props.reload();
  undoing.value = false;
}
</script>

<template>
  <section class="k-surface recent-merges" data-recent-merges>
    <h3 class="spa-text-heading k-heading">{{ t('housekeeping.recent_merges_heading') }}</h3>
    <div class="spa-text-body k-muted">{{ t('housekeeping.recent_merges_hint') }}</div>
    <div v-for="merge in merges" :key="merge.id" class="recent-merge">
      <div class="recent-merge-names spa-text-body">
        {{
          t('housekeeping.recent_merge_row', {
            merged: merge.merged_name,
            keeper: merge.keeper_name,
            score: percent(merge.score),
          })
        }}
      </div>
      <div class="spa-text-small k-muted">{{ merge.merged_at.slice(0, 10) }}</div>
      <q-btn
        flat
        color="primary"
        icon="undo"
        :label="t('housekeeping.recent_merge_undo')"
        :disable="undoing"
        @click="undo(merge)"
      />
    </div>
  </section>
</template>

<style scoped>
.recent-merges {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.recent-merge {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.recent-merge-names {
  flex: 1 1 160px;
  overflow-wrap: anywhere;
}
</style>
