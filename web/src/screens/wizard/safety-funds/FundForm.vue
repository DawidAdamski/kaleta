<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a fund, or edits the one it is given. A derived target is the API's figure for
 * the chosen multiplier (`spending_targets` of the board); its refusals stand at the field.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { KINDS } from './fundText';

type Schemas = components['schemas'];
type Card = Schemas['ReserveFundCard'];
type Kind = Schemas['ReserveFundKind'];
type Account = Schemas['AccountResponse'];

const props = defineProps<{
  fund: Card | null;
  /** On the Goals filter a new fund is a goal. */
  goalsOnly: boolean;
  accounts: readonly Account[];
  monthlySpending: string;
  spendingTargets: readonly Schemas['SpendingTarget'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = [
  'name',
  'kind',
  'target_amount',
  'backing_account_id',
  'emergency_multiplier',
  'target_from_spending',
  'target_date',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  kind: 'emergency' as Kind,
  name: '',
  multiplier: '3',
  derived: false,
  target: '0',
  date: '',
  account: null as number | null,
});

const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() =>
  [...props.accounts]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
);
const typedAccount = ref('');
const shownAccounts = computed(() => {
  const wanted = typedAccount.value.toLocaleLowerCase();
  return accountOptions.value.filter((option) => option.label.toLocaleLowerCase().includes(wanted));
});
function filterAccounts(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typedAccount.value = text;
  });
}

const kindOptions = computed(() =>
  KINDS.map((kind) => ({ value: kind, label: t(`safety_funds.kind_${kind}`) })),
);
const emergency = computed(() => form.kind === 'emergency');
const goal = computed(() => form.kind === 'vacation');
const months = computed(() => Number(form.multiplier) || 3);
const derivedTarget = computed(
  () => props.spendingTargets.find((row) => row.months === months.value)?.target ?? '0.00',
);
const hint = computed(() =>
  t('safety_funds.target_from_spending_hint', {
    months: months.value,
    average: figuresText(props.monthlySpending),
    target: figuresText(derivedTarget.value),
  }),
);

function defaultName(kind: Kind): string {
  return t(`safety_funds.default_name_${kind}`);
}

function firstAccount(): number | null {
  return accountOptions.value[0]?.value ?? null;
}

function blank(): typeof form {
  const kind: Kind = props.goalsOnly ? 'vacation' : 'emergency';
  return {
    kind,
    name: props.goalsOnly ? t('safety_funds.default_name_goal') : defaultName(kind),
    multiplier: '3',
    derived: false,
    target: '0',
    date: '',
    account: firstAccount(),
  };
}

function filled(fund: Card): typeof form {
  const known = props.accounts.some((account) => account.id === fund.backing_account_id);
  return {
    kind: fund.kind,
    name: fund.name,
    multiplier: String(fund.emergency_multiplier ?? 3),
    derived: fund.target_from_spending,
    target: fund.target_amount,
    date: fund.target_date ?? '',
    account: known ? (fund.backing_account_id ?? null) : firstAccount(),
  };
}

function reset(): void {
  clear();
  typedAccount.value = '';
  Object.assign(form, props.fund === null ? blank() : filled(props.fund));
}

/** A new fund takes the name of its kind until the member names it. */
function changeKind(kind: Kind): void {
  form.kind = kind;
  if (kind !== 'emergency') form.derived = false;
  if (props.fund === null) form.name = defaultName(kind);
}

/** A fund kept in an envelope (a category) is edited without its backing: the form picks
 * accounts only, and sending one would turn the envelope into an account-backed fund. */
const envelope = computed(() => props.fund?.backing_mode === 'envelope');

function fields() {
  return {
    name: form.name.trim() || defaultName(form.kind),
    kind: form.kind,
    target_amount: form.target || '0',
    emergency_multiplier: emergency.value ? months.value : null,
    target_from_spending: emergency.value && form.derived,
    target_date: goal.value ? form.date || null : null,
  };
}

function account() {
  return { backing_mode: 'account' as const, backing_account_id: form.account };
}

function send() {
  const fund = props.fund;
  if (fund === null) {
    return api.POST('/api/v1/reserve-funds/', { body: { ...fields(), ...account() } });
  }
  return api.PUT('/api/v1/reserve-funds/{fund_id}', {
    params: { path: { fund_id: fund.id } },
    body: envelope.value ? fields() : { ...fields(), ...account() },
  });
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await send();
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message: t('safety_funds.saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="fund === null ? t('safety_funds.dialog_title') : t('safety_funds.dialog_edit_title')"
    :save="save"
    :width="520"
    @reset="reset"
  >
    <q-select
      :model-value="form.kind"
      :options="kindOptions"
      emit-value
      map-options
      :label="t('safety_funds.kind')"
      v-bind="errorProps('kind')"
      @update:model-value="changeKind"
    />
    <q-input v-model="form.name" :label="t('safety_funds.name')" v-bind="errorProps('name')" />
    <div v-if="emergency" class="fund-multiplier">
      <span class="spa-text-body k-muted">{{ t('safety_funds.multiplier') }}</span>
      <q-input
        v-model="form.multiplier"
        class="spa-grow"
        type="number"
        min="1"
        max="24"
        step="1"
        inputmode="numeric"
        :aria-label="t('safety_funds.multiplier')"
        v-bind="errorProps('emergency_multiplier')"
      />
      <span class="spa-text-body k-muted">{{ t('safety_funds.multiplier_unit') }}</span>
    </div>
    <div v-if="emergency">
      <q-toggle v-model="form.derived" :label="t('safety_funds.target_from_spending')" />
      <div v-if="form.derived" class="spa-text-small k-muted">{{ hint }}</div>
    </div>
    <amount-field
      v-model="form.target"
      :label="t('safety_funds.target')"
      :disable="emergency && form.derived"
      v-bind="errorProps('target_amount')"
    />
    <q-input
      v-if="goal"
      v-model="form.date"
      type="date"
      stack-label
      :label="t('safety_funds.target_date')"
      v-bind="errorProps('target_date')"
    />
    <q-select
      v-if="!envelope && accountOptions.length"
      v-model="form.account"
      :options="shownAccounts"
      emit-value
      map-options
      use-input
      hide-selected
      fill-input
      input-debounce="0"
      :label="t('safety_funds.backing_account')"
      v-bind="errorProps('backing_account_id')"
      @filter="filterAccounts"
    />
    <div v-else-if="!envelope" class="spa-text-body k-trend--warn">
      {{ t('safety_funds.need_account') }}
    </div>
  </form-dialog>
</template>

<style scoped>
.fund-multiplier {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
