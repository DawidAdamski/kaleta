<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify, type QTableColumn } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import DataTable from '../../components/DataTable.vue';
import EmptyList from '../../components/EmptyList.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import AppLink from '../../shell/AppLink.vue';
import { useSessionStore } from '../../stores/session';
import type { Payee } from '../transactions/PayeeField.vue';
import PlannedForm from './PlannedForm.vue';
import PlannedRow from './PlannedRow.vue';
import PriceDrifts from './PriceDrifts.vue';

type Plan = components['schemas']['PlannedTransactionListItem'];

const lookback_days = useSessionStore().current().payment_calendar_overdue_days;
const { items: plans, failed, reload } = useList(() => api.GET('/api/v1/planned-transactions/'));
const priceDrifts = useList(() => api.GET('/api/v1/planned-transactions/price-drifts'));
const drifts = priceDrifts.items;
const accounts = useList(() => api.GET('/api/v1/accounts/'));
const categories = useList(() => api.GET('/api/v1/categories/options'));
const payeeList = useList(() => api.GET('/api/v1/payees/'));
/** The card stands over the table, so neither is shown until both are known. */
const ready = computed(() => drifts.value !== null || priceDrifts.failed.value);
const payees = computed<readonly Payee[]>(() =>
  (payeeList.items.value ?? []).map(({ id, name }) => ({ id, name })),
);

/** After a plan came, went or changed: its payee may be new, its price settled. */
async function reloadAll(): Promise<void> {
  await Promise.all([reload(), priceDrifts.reload(), payeeList.reload()]);
}

function column(
  name: keyof Plan & string,
  label: string,
  align: 'left' | 'right' | 'center' = 'left',
): QTableColumn<Plan> {
  return { name, label, field: name, align };
}

const columns: QTableColumn<Plan>[] = [
  column('name', t('planned.name')),
  column('account_name', t('common.account')),
  column('target_account_name', t('transactions.to_account')),
  column('category_name', t('common.category')),
  column('type', t('common.type')),
  column('signed_amount', t('common.amount'), 'right'),
  column('frequency', t('planned.frequency')),
  column('next_occurrence', t('planned.next_occurrence')),
  column('end_date', t('planned.end_date_column')),
  column('is_active', t('planned.active'), 'center'),
  column('id', ''),
];

/** The plan a dialog is about; `null` in the form means a new one. */
const subject = shallowRef<Plan | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);
/** A plan whose button was pressed: a second press waits for the first answer. */
const busy = ref<number | null>(null);

function openForm(plan: Plan | null): void {
  subject.value = plan;
  formOpen.value = true;
}

function askToDelete(plan: Plan): void {
  subject.value = plan;
  deleteOpen.value = true;
}

async function once(plan: Plan, act: () => Promise<void>): Promise<void> {
  if (busy.value !== null) return;
  busy.value = plan.id;
  try {
    await act();
  } finally {
    busy.value = null;
  }
}

function path(plan: Plan) {
  return { params: { path: { pt_id: plan.id } } };
}

async function toggle(plan: Plan): Promise<void> {
  await once(plan, async () => {
    await api.POST('/api/v1/planned-transactions/{pt_id}/toggle-active', path(plan));
    // Also after a refusal: the plan may be gone already.
    await reloadAll();
  });
}

async function postDue(plan: Plan): Promise<void> {
  await once(plan, async () => {
    const { data } = await api.POST('/api/v1/planned-transactions/{pt_id}/post-due', {
      params: { path: { pt_id: plan.id }, query: { lookback_days } },
    });
    if (data !== undefined) {
      const name = plan.name;
      Notify.create(
        data.posted > 0
          ? { type: 'positive', message: t('planned.posted', { count: data.posted, name }) }
          : { type: 'info', message: t('planned.posted_none', { name }) },
      );
    }
    await reloadAll();
  });
}

async function remove(): Promise<void> {
  const plan = subject.value;
  if (plan === null) return;
  const { response } = await api.DELETE('/api/v1/planned-transactions/{pt_id}', path(plan));
  if (response.ok) Notify.create({ type: 'positive', message: t('planned.deleted') });
  await reloadAll();
}
</script>

<template>
  <page-title :title="t('planned.title')">
    <div class="planned-actions">
      <app-link path="/payment-calendar" class="planned-link">
        <q-btn
          flat
          class="k-accent-text"
          icon="calendar_month"
          :label="t('planned.calendar_view')"
        />
      </app-link>
      <q-btn color="primary" icon="add" :label="t('planned.add')" @click="openForm(null)" />
    </div>
  </page-title>
  <load-failed v-if="plans === null && failed" @retry="reloadAll" />
  <template v-else-if="plans !== null && ready">
    <price-drifts v-if="drifts?.length" :drifts="drifts" @changed="reloadAll" />
    <empty-list
      v-if="plans.length === 0"
      icon="event_repeat"
      :title="t('planned.no_planned')"
      :hint="t('planned.no_planned_hint')"
    />
    <data-table v-else :rows="plans" :columns="columns">
      <template #row="{ row }">
        <planned-row
          :plan="row"
          @toggle="toggle(row)"
          @post="postDue(row)"
          @edit="openForm(row)"
          @delete="askToDelete(row)"
        />
      </template>
    </data-table>
  </template>
  <planned-form
    v-model="formOpen"
    :plan="subject"
    :accounts="accounts.items.value ?? []"
    :categories="categories.items.value ?? []"
    :payees="payees"
    @changed="reloadAll"
  />
  <confirm-dialog
    v-model="deleteOpen"
    :question="t('planned.delete_confirm', { name: subject?.name ?? '' })"
    @confirm="remove"
  />
</template>

<style scoped>
.planned-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.planned-link {
  display: inline-flex;
  text-decoration: none;
}
</style>
