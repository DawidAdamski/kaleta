<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a credit card, or changes the one it is given. A new card goes on a credit
 * account that has no card or loan yet, chosen first when there is one, or on a new
 * account. A card can move to another such account. What may be saved is the API's
 * to say; its refusals stand at their field.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, watch } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { wholeNumber } from './creditText';

type Card = components['schemas']['CardView'];
type FreeAccount = components['schemas']['CreditAccountOption'];
type Mode = 'existing' | 'new';

const FIELDS = [
  'account_id',
  'name',
  'owed',
  'credit_limit',
  'statement_day',
  'payment_due_day',
  'apr',
  'min_payment_floor',
] as const;

const props = defineProps<{ card: Card | null; freeAccounts: readonly FreeAccount[] }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const mode = ref<Mode>('new');
const form = reactive({
  account: null as number | null,
  name: '',
  limit: '0',
  owed: '0',
  statementDay: '1',
  dueDay: '25',
  apr: '0',
  floor: '30',
});

const adding = computed(() => props.card === null);
const modes = computed(() => [
  { value: 'existing', label: t('credit.use_existing') },
  { value: 'new', label: t('credit.create_account') },
]);
/** Where the card can go: the free accounts, and in an edit the one it is on. */
const accountOptions = computed(() => {
  const options = props.freeAccounts.map((account) => ({ value: account.id, label: account.name }));
  const card = props.card;
  return card === null
    ? options
    : [{ value: card.account_id, label: card.account_name }, ...options];
});

/** What a form starts with: the card's terms, or those of the old page's new card. */
function startTerms(card: Card | null) {
  if (card === null) {
    return { limit: '0', statementDay: '1', dueDay: '25', apr: '0', floor: '30' };
  }
  return {
    limit: card.credit_limit,
    statementDay: String(card.statement_day),
    dueDay: String(card.payment_due_day),
    apr: card.apr,
    floor: card.min_payment_floor,
  };
}

/** Where a new card goes first: on an account without a card, when there is one. */
function chooseDefaultAccount(): void {
  const card = props.card;
  mode.value = card === null && props.freeAccounts.length > 0 ? 'existing' : 'new';
  form.account = card?.account_id ?? props.freeAccounts[0]?.id ?? null;
}

function reset(): void {
  clear();
  Object.assign(form, startTerms(props.card), { name: '', owed: '0' });
  chooseDefaultAccount();
}

// The accounts may arrive after the form opened; until the member picks, they decide.
watch(
  () => props.freeAccounts,
  (now, before) => {
    if (open.value && props.card === null && before.length === 0 && now.length > 0) {
      chooseDefaultAccount();
    }
  },
);

function terms() {
  return {
    credit_limit: form.limit,
    statement_day: wholeNumber(form.statementDay),
    payment_due_day: wholeNumber(form.dueDay),
    apr: form.apr,
    min_payment_floor: form.floor,
  };
}

function send() {
  const card = props.card;
  if (card !== null) {
    return api.PATCH('/api/v1/credit/cards/{card_id}', {
      params: { path: { card_id: card.id } },
      body: { account_id: form.account, ...terms() },
    });
  }
  const existing = mode.value === 'existing';
  const where = {
    account_id: existing ? form.account : null,
    name: existing ? null : form.name,
    owed: form.owed,
  };
  return api.POST('/api/v1/credit/cards', { body: { ...where, ...terms() } });
}

async function save(): Promise<boolean> {
  clear();
  const { data, response } = await send();
  if (response.status === 404) {
    // The card is gone: there is nothing left to edit.
    emit('changed');
    return true;
  }
  if (data === undefined) {
    // The account chosen may have gone or got a card meanwhile.
    if (response.status === 409 || response.status === 422) emit('changed');
    return false;
  }
  Notify.create({ type: 'positive', message: t('credit.card_saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="adding ? t('credit.new_card_title') : t('credit.edit_card_title')"
    :save="save"
    @reset="reset"
  >
    <q-option-group
      v-if="adding && freeAccounts.length > 0"
      v-model="mode"
      inline
      type="radio"
      :options="modes"
      :aria-label="t('credit.account_choice')"
    />
    <q-select
      v-if="!adding || mode === 'existing'"
      v-model="form.account"
      emit-value
      map-options
      :options="accountOptions"
      :label="t('credit.field_account')"
      v-bind="errorProps('account_id')"
    />
    <q-input
      v-if="adding && mode === 'new'"
      v-model="form.name"
      :label="t('credit.field_name')"
      v-bind="errorProps('name')"
    />
    <div class="card-pair">
      <amount-field
        v-model="form.limit"
        class="spa-grow"
        :label="t('credit.field_credit_limit')"
        v-bind="errorProps('credit_limit')"
      />
      <amount-field
        v-if="adding && mode === 'new'"
        v-model="form.owed"
        class="spa-grow"
        :label="t('credit.field_current_balance')"
        v-bind="errorProps('owed')"
      />
    </div>
    <div class="card-pair">
      <q-input
        v-model="form.statementDay"
        class="spa-grow"
        type="number"
        min="1"
        max="28"
        step="1"
        inputmode="numeric"
        :label="t('credit.field_statement_day')"
        v-bind="errorProps('statement_day')"
      />
      <q-input
        v-model="form.dueDay"
        class="spa-grow"
        type="number"
        min="1"
        max="28"
        step="1"
        inputmode="numeric"
        :label="t('credit.field_payment_due_day')"
        v-bind="errorProps('payment_due_day')"
      />
    </div>
    <div class="card-pair">
      <amount-field
        v-model="form.apr"
        class="spa-grow"
        :label="t('credit.field_apr')"
        v-bind="errorProps('apr')"
      />
      <amount-field
        v-model="form.floor"
        class="spa-grow"
        :label="t('credit.field_min_floor')"
        v-bind="errorProps('min_payment_floor')"
      />
    </div>
  </form-dialog>
</template>

<style scoped>
.card-pair {
  display: flex;
  gap: 8px;
}
</style>
