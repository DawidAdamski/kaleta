<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Plans a candidate, pre-filled from it. Every field is sent as it stands, so a
 * category taken away is a plan without one. The server detects the candidate again.
 */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import CategoryPicker from '../../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { cadenceText } from './radarText';

type Schemas = components['schemas'];
type Candidate = Schemas['RadarCandidateResponse'];

const props = defineProps<{
  candidate: Candidate | null;
  accounts: readonly Schemas['AccountResponse'][];
  categories: readonly Schemas['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['name', 'amount', 'start_date', 'account_id', 'category_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  name: '',
  amount: '',
  start: '',
  account: null as number | null,
  category: null as number | null,
});

const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() =>
  [...props.accounts]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
);

function reset(): void {
  clear();
  const found = props.candidate;
  if (found === null) return;
  Object.assign(form, {
    name: found.name,
    amount: found.typical_amount,
    start: found.next_expected_at,
    account: found.account_id,
    category: found.category_id,
  });
}

const errored = computed(() => FIELDS.some((name) => errorProps(name).error));

async function save(): Promise<boolean> {
  const found = props.candidate;
  if (found === null) return false;
  clear();
  const { response } = await api.POST('/api/v1/unplanned-radar/candidates/plan', {
    body: {
      key: found.key,
      name: form.name,
      amount: form.amount,
      start_date: form.start || null,
      account_id: form.account,
      category_id: form.category,
    },
  });
  // 404: the cost is no longer on the radar, so there is nothing left to plan.
  if (!response.ok && (response.status !== 404 || errored.value)) return false;
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('unplanned_radar.created', { name: form.name }) });
  }
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('unplanned_radar.dialog_title')"
    :save="save"
    :action="{ label: t('unplanned_radar.plan_it'), icon: 'check' }"
    @reset="reset"
  >
    <div v-if="candidate" class="spa-text-body k-muted">
      {{ t('unplanned_radar.dialog_hint', { count: candidate.occurrences }) }}
    </div>
    <q-input
      v-model="form.name"
      :label="t('unplanned_radar.field_name')"
      v-bind="errorProps('name')"
    />
    <div class="radar-pair">
      <amount-field
        v-model="form.amount"
        class="spa-grow"
        :label="t('unplanned_radar.field_amount')"
        v-bind="errorProps('amount')"
      />
      <q-input
        v-model="form.start"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('unplanned_radar.field_start')"
        v-bind="errorProps('start_date')"
      />
    </div>
    <q-select
      v-model="form.account"
      :options="accountOptions"
      emit-value
      map-options
      :label="t('unplanned_radar.field_account')"
      v-bind="errorProps('account_id')"
    />
    <category-picker
      v-model="form.category"
      clearable
      type="expense"
      :options="categories"
      :label="t('unplanned_radar.field_category')"
      v-bind="errorProps('category_id')"
    />
    <div v-if="candidate" class="spa-text-body k-muted">
      {{
        t('unplanned_radar.field_frequency_value', {
          label: t('unplanned_radar.field_frequency'),
          value: cadenceText(candidate.frequency, candidate.interval),
        })
      }}
    </div>
  </form-dialog>
</template>

<style scoped>
.radar-pair {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
