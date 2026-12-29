<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Quick actions: six pages one click away. */
import { t, type MessageKey } from '../../../i18n';
import { useOpenPage } from '../../../shell/navigation';
import ActivityCard from './ActivityCard.vue';

defineProps<{ cols: number; rows: number }>();

interface Action {
  readonly icon: string;
  readonly labelKey: MessageKey;
  readonly path: string;
}

const ACTIONS: readonly Action[] = [
  { icon: 'add', labelKey: 'dashboard_widgets.qa_add_tx', path: '/transactions' },
  { icon: 'insights', labelKey: 'dashboard_widgets.qa_forecast', path: '/forecast' },
  { icon: 'assessment', labelKey: 'dashboard_widgets.qa_reports', path: '/reports' },
  {
    icon: 'account_balance_wallet',
    labelKey: 'dashboard_widgets.qa_net_worth',
    path: '/net-worth',
  },
  { icon: 'rule', labelKey: 'dashboard_widgets.qa_budgets', path: '/budgets' },
  { icon: 'upload_file', labelKey: 'dashboard_widgets.qa_import', path: '/import' },
];

const openPage = useOpenPage();
</script>

<template>
  <activity-card
    :title="t('dashboard_widgets.quick_actions')"
    :subtitle="t('dashboard_widgets.quick_actions_sub')"
    :loading="false"
    :failed="false"
  >
    <div class="quick-actions">
      <q-btn
        v-for="action in ACTIONS"
        :key="action.path"
        flat
        color="primary"
        class="quick-action"
        :icon="action.icon"
        :label="t(action.labelKey)"
        @click="openPage(action.path)"
      />
    </div>
  </activity-card>
</template>

<style scoped>
.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  width: 100%;
}
.quick-action {
  flex: 1;
  min-width: 160px;
}
</style>
