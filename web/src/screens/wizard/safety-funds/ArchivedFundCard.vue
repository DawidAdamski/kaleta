<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A retired fund: what it was for, and the way back. */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { KIND_ICONS } from './fundText';

defineProps<{ fund: components['schemas']['ReserveFundCard'] }>();
defineEmits<{ unarchive: []; delete: [] }>();
</script>

<template>
  <q-card class="k-surface archived-card" flat>
    <div class="archived-name">
      <q-icon :name="KIND_ICONS[fund.kind]" size="1.3rem" class="k-muted" />
      <div>
        <div class="spa-text-subheading">{{ fund.name }}</div>
        <div class="spa-text-small k-muted">
          {{ t('safety_funds.backed_by', { account: fund.backing_account_name ?? '—' }) }}
        </div>
      </div>
    </div>
    <div class="archived-actions">
      <span class="spa-text-body k-muted">{{ figuresText(fund.target_amount) }}</span>
      <icon-button
        icon="unarchive"
        color="primary"
        :name="t('safety_funds.unarchive')"
        @click="$emit('unarchive')"
      />
      <icon-button
        icon="delete"
        color="negative"
        :name="t('safety_funds.delete')"
        @click="$emit('delete')"
      />
    </div>
  </q-card>
</template>

<style scoped>
.archived-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
  opacity: 0.75;
}
.archived-name {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.archived-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
.archived-actions > span {
  margin-right: 8px;
}
</style>
