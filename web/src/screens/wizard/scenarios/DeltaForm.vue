<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One change of one kind. It is not kept anywhere: `add` runs the simulation with it,
 * and the change joins the list only when the API took it. A refusal stands at its
 * field, in the member's language.
 */
import { computed, reactive } from 'vue';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import { t } from '../../../i18n';
import { today } from '../personal-loans/loansText';
import { CADENCES, type Cadence, type Delta, type DeltaKind } from './scenarioText';

const props = defineProps<{
  kind: DeltaKind;
  /** Where the new change stands in the list, so that a refusal finds its field. */
  index: number;
  add: (delta: Delta) => Promise<boolean>;
}>();
const open = defineModel<boolean>({ required: true });

const PARTS = ['label', 'start_date', 'amount', 'percent', 'cadence'] as const;
const names = () => [
  `deltas.${props.index}`,
  ...PARTS.map((part) => `deltas.${props.index}.${part}`),
];
const { clear, errorProps } = useFieldErrors(names, open);

/** The refusal of one part of the change; one of the whole change stands at the amount. */
function at(part: (typeof PARTS)[number]) {
  const own = errorProps(`deltas.${props.index}.${part}`);
  if (own.error || (part !== 'amount' && part !== 'percent')) return own;
  return errorProps(`deltas.${props.index}`);
}

const form = reactive({
  label: '',
  asPercent: true,
  value: '',
  cadence: 'monthly' as Cadence,
  start: '',
});

const income = computed(() => props.kind === 'income_change');
const modeOptions = computed(() => [
  { value: true, label: t('scenarios.as_percent') },
  { value: false, label: t('scenarios.as_amount') },
]);
const cadenceOptions = computed(() =>
  CADENCES.map((cadence) => ({ value: cadence, label: t(`scenarios.cadence_${cadence}`) })),
);
const percent = computed(() => income.value && form.asPercent);

function reset(): void {
  clear();
  Object.assign(form, {
    label: '',
    asPercent: true,
    value: '',
    cadence: 'monthly',
    start: today(),
  });
}

async function save(): Promise<boolean> {
  clear();
  const delta: Delta = {
    kind: props.kind,
    // A change left unnamed is called after its kind, as the old page did.
    label: form.label.trim() || t(`scenarios.default_label_${props.kind}`),
    start_date: form.start,
    amount: percent.value ? null : form.value,
    percent: percent.value ? form.value : null,
    cadence: props.kind === 'recurring' ? form.cadence : null,
  };
  return props.add(delta);
}
</script>

<template>
  <form-dialog v-model="open" :title="t(`scenarios.add_${kind}`)" :save="save" @reset="reset">
    <div class="spa-text-body k-muted">{{ t(`scenarios.hint_${kind}`) }}</div>
    <q-input
      v-model="form.label"
      :label="t('scenarios.label')"
      maxlength="100"
      v-bind="at('label')"
    />
    <q-btn-toggle
      v-if="income"
      v-model="form.asPercent"
      class="k-segment delta-mode"
      :options="modeOptions"
      dense
      unelevated
      no-caps
      toggle-text-color="info"
    />
    <amount-field
      v-model="form.value"
      signed
      :label="t('scenarios.amount')"
      v-bind="at(percent ? 'percent' : 'amount')"
    />
    <q-select
      v-if="kind === 'recurring'"
      v-model="form.cadence"
      :options="cadenceOptions"
      emit-value
      map-options
      :label="t('scenarios.cadence')"
      v-bind="at('cadence')"
    />
    <q-input
      v-model="form.start"
      type="date"
      stack-label
      :label="t('scenarios.start_date')"
      v-bind="at('start_date')"
    />
  </form-dialog>
</template>

<style scoped>
.delta-mode {
  align-self: flex-start;
}
</style>
