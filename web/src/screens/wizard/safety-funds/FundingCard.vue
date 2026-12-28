<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Turns the monthly total into a monthly planned transfer into the fund's account
 * (KAL-IRR-003, -006). Whether it can, and from when, is the plan's `funding`.
 */
import { Notify } from 'quasar';
import { computed, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t, type MessageKey } from '../../../i18n';
import { figuresText } from '../../../money';
import { otherAccounts } from './fundText';

type Schemas = components['schemas'];
type Plan = Schemas['IrregularFundPlan'];

const props = defineProps<{
  plan: Plan;
  accounts: readonly Schemas['AccountResponse'][];
  readOnly: boolean;
}>();

const WHY_NOT: Readonly<Record<Exclude<Schemas['IrregularFundingState'], 'ready'>, MessageKey>> = {
  needs_account: 'irregular_fund.needs_account',
  needs_items: 'irregular_fund.needs_items',
  needs_source: 'irregular_fund.needs_source',
};

const state = computed(() => props.plan.funding?.state ?? 'needs_account');
const sources = computed(() =>
  otherAccounts(props.accounts, { backing_account_id: props.plan.backing_account_id }),
);
const source = ref<number | null>(null);
const start = ref('');
const busy = ref(false);
const always = ref(true);
const { clear, errorProps } = useFieldErrors(['from_account_id', 'start_date'] as const, always);

watch(
  () => [sources.value, props.plan.funding?.start_date] as const,
  ([options, day]) => {
    if (source.value === null || !options.some((option) => option.value === source.value)) {
      source.value = options[0]?.value ?? null;
    }
    if (start.value === '' && day) start.value = day;
  },
  { immediate: true },
);

async function create(): Promise<void> {
  if (busy.value || source.value === null) return;
  busy.value = true;
  clear();
  try {
    const { data } = await api.POST('/api/v1/reserve-funds/{fund_id}/funding', {
      params: { path: { fund_id: props.plan.fund_id } },
      body: { from_account_id: source.value, start_date: start.value || null },
    });
    if (data) {
      const amount = figuresText(data.amount);
      Notify.create({ type: 'positive', message: t('irregular_fund.funding_created', { amount }) });
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <q-card class="k-surface fund-section" flat>
    <h3 class="k-heading spa-text-heading">{{ t('irregular_fund.funding_title') }}</h3>
    <div v-if="state !== 'ready' && state !== 'needs_source'" class="spa-text-body k-muted">
      {{ t(WHY_NOT[state]) }}
    </div>
    <template v-else>
      <div class="spa-text-body">
        {{
          t('irregular_fund.funding_body', {
            amount: figuresText(plan.monthly_total),
            account: plan.backing_account_name ?? '—',
          })
        }}
      </div>
      <div v-if="state === 'needs_source'" class="spa-text-body k-muted">
        {{ t(WHY_NOT.needs_source) }}
      </div>
      <form v-else-if="!readOnly" class="funding-form" novalidate @submit.prevent="create">
        <q-select
          v-model="source"
          class="funding-source"
          :options="sources"
          emit-value
          map-options
          :label="t('irregular_fund.from_account')"
          v-bind="errorProps('from_account_id')"
        />
        <q-input
          v-model="start"
          type="date"
          stack-label
          :label="t('irregular_fund.start_date')"
          v-bind="errorProps('start_date')"
        />
        <q-btn
          color="primary"
          no-caps
          type="submit"
          :loading="busy"
          :label="t('irregular_fund.create_funding')"
        />
      </form>
    </template>
  </q-card>
</template>

<style scoped>
.fund-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.funding-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
}
.funding-source {
  width: 256px;
  max-width: 100%;
}
</style>
