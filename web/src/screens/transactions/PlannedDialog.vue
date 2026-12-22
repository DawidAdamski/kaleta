<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * An upcoming planned row: the plan behind it, and what can be done with this one
 * occurrence. Record it (the form, filled from the plan), skip it, or open the plan.
 */
import { Notify } from 'quasar';
import { ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { signedFiguresText } from '../../money';
import AppLink from '../../shell/AppLink.vue';
import { amountTone } from './ledgerText';

type Row = components['schemas']['LedgerRow'];
type Plan = components['schemas']['PlannedTransactionResponse'];

const props = defineProps<{ row: Row | null }>();
const emit = defineEmits<{ record: [key: string]; changed: [] }>();
const open = defineModel<boolean>({ required: true });
const plan = shallowRef<Plan | null>(null);
const busy = ref(false);

watch(open, async (now) => {
  if (!now || props.row?.planned == null) return;
  plan.value = null;
  const { data, response } = await api.GET('/api/v1/planned-transactions/{pt_id}', {
    params: { path: { pt_id: props.row.planned.plan_id } },
  });
  if (data !== undefined) plan.value = data;
  else if (response.status === 404) {
    // The plan went since the page was drawn; its toast has said so.
    open.value = false;
    emit('changed');
  }
});

function repeats(value: Plan): string {
  const base = t(`planned.freq_${value.frequency}`);
  return value.interval === 1 ? base : `${t('planned.every')} ${value.interval} × ${base}`;
}

function record(): void {
  const key = props.row?.planned?.key;
  if (key === undefined) return;
  open.value = false;
  emit('record', key);
}

async function skip(): Promise<void> {
  const planned = props.row?.planned;
  if (busy.value || planned == null || props.row === null) return;
  busy.value = true;
  const { response } = await api.POST(
    '/api/v1/planned-transactions/{pt_id}/occurrences/{occurrence_date}/skip',
    { params: { path: { pt_id: planned.plan_id, occurrence_date: props.row.date } } },
  );
  busy.value = false;
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('transactions.planned_skipped') });
    open.value = false;
  }
  emit('changed');
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('transactions.planned_detail_title')">
    <q-card v-if="row !== null" class="spa-side-card planned-card" data-planned-dialog>
      <h2 class="spa-text-heading">{{ t('transactions.planned_detail_title') }}</h2>
      <div class="spa-text-body">{{ row.planned?.plan_name }}</div>
      <div class="k-mono spa-text-subheading" :class="amountTone(row)">
        {{ signedFiguresText(row.amount) }} {{ row.currency }}
      </div>
      <dl class="spa-pairs spa-text-small">
        <dt class="k-muted">{{ t('common.date') }}</dt>
        <dd>{{ row.date }}</dd>
        <dt class="k-muted">{{ t('common.account') }}</dt>
        <dd>{{ row.account_name }}</dd>
        <dt class="k-muted">{{ t('common.category') }}</dt>
        <dd>{{ row.category?.label ?? '—' }}</dd>
        <dt class="k-muted">{{ t('common.type') }}</dt>
        <dd>{{ t(`common.${row.type}`) }}</dd>
        <template v-if="plan !== null">
          <dt class="k-muted">{{ t('transactions.planned_detail_frequency') }}</dt>
          <dd>{{ repeats(plan) }}</dd>
          <template v-if="plan.description">
            <dt class="k-muted">{{ t('common.description') }}</dt>
            <dd>{{ plan.description }}</dd>
          </template>
        </template>
      </dl>
      <div class="k-muted spa-text-small">{{ t('transactions.planned_detail_hint') }}</div>
      <div class="spa-dialog-actions planned-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
        <app-link path="/planned" class="planned-link">
          <q-btn
            flat
            color="primary"
            icon="open_in_new"
            :label="t('transactions.planned_open_plan')"
          />
        </app-link>
        <q-btn
          flat
          color="primary"
          icon="event_busy"
          :loading="busy"
          :label="t('transactions.planned_skip')"
          @click="skip"
        />
        <q-btn
          color="primary"
          icon="playlist_add_check"
          :label="t('transactions.planned_record')"
          @click="record"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.planned-card {
  width: 480px;
}
.planned-actions {
  flex-wrap: wrap;
}
.planned-link {
  display: inline-flex;
}
</style>
