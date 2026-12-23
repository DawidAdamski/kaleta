<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a transaction, or edits the one `transactionId` names. With `plannedKey`
 * (`planned:<id>:<date>`) it adds one filled from that occurrence of a plan.
 *
 * The form is open while it is mounted: `closed` says that it can go. `saved`
 * names the rows written, after each save. What may be saved is the API's to say;
 * its refusals stand at their field.
 */
import { Notify } from 'quasar';
import { computed, nextTick, reactive, ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import { onRefusal } from '../../api/session';
import AmountField from '../../components/AmountField.vue';
import CategoryPicker from '../../components/CategoryPicker.vue';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { readAmount, sameAmount } from '../../money';
import PayeeField, { type Payee } from './PayeeField.vue';
import SplitEditor, { type SplitLine } from './SplitEditor.vue';

type Schemas = components['schemas'];
type Kind = Schemas['TransactionType'];
type Account = Schemas['AccountResponse'];
type Transaction = Schemas['TransactionResponse'];
type Suggestion = Schemas['CategorisationRuleSuggestion'];

const props = defineProps<{
  transactionId?: number;
  plannedKey?: string;
  /** Edit with the split lines open, as the row's "Split" action does. */
  split?: boolean;
}>();
const emit = defineEmits<{ saved: [ids: number[]]; closed: [] }>();

const FIELDS = [
  'account_id',
  'from_account_id',
  'to_account_id',
  'type',
  'amount',
  'exchange_rate',
  'to_amount',
  'description',
  'notes',
  'payee_id',
  'payee_name',
  'category_id',
  'splits',
  'date',
  'tag_ids',
] as const;
type Field = (typeof FIELDS)[number];

const open = ref(false);
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const accounts = shallowRef<readonly Account[]>([]);
const categories = shallowRef<readonly Schemas['CategoryOption'][]>([]);
const tags = shallowRef<readonly Schemas['TagResponse'][]>([]);
const payees = shallowRef<readonly Payee[]>([]);

const form = reactive({
  type: 'expense' as Kind,
  account: null as number | null,
  toAccount: null as number | null,
  amount: '',
  rate: '',
  toAmount: '',
  description: '',
  notes: '',
  payee: null as Payee | null,
  category: null as number | null,
  split: false,
  lines: [] as SplitLine[],
  date: '',
  tags: [] as number[],
});
/** The row as it was loaded, for an edit. */
const loaded = shallowRef<Transaction | null>(null);
/** For an occurrence of a plan, the plan, so that the new row settles it. */
const plannedId = ref<number | null>(null);
/** Who changed the row since it was loaded, when a save was refused for that. */
const stale = ref<{ readonly by: string | null } | null>(null);
const suggestion = shallowRef<Suggestion | null>(null);
const suggesting = ref(false);
/** Set by Ctrl/⌘+Enter and "Save and add next": the form stays open for the next one. */
let keepOpen = false;

const adding = computed(() => props.transactionId === undefined);
const internalTransfer = computed(() => loaded.value?.is_internal_transfer === true);
const transfer = computed(() => form.type === 'transfer');
const transferAdd = computed(() => transfer.value && adding.value);
const kindOptions = computed(() =>
  (['expense', 'income', 'transfer'] as const).map((kind) => ({
    value: kind,
    label: t(`common.${kind}`),
  })),
);
const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() =>
  [...accounts.value]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
);
const tagOptions = computed(() =>
  [...tags.value]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((tag) => ({ value: tag.id, label: tag.name })),
);
const categoryType = computed(() => (form.type === 'income' ? 'income' : 'expense'));

function currencyOf(id: number | null): string | undefined {
  return accounts.value.find((account) => account.id === id)?.currency;
}
const fromCurrency = computed(() => currencyOf(form.account) ?? '');
const toCurrency = computed(() => currencyOf(form.toAccount) ?? '');
/** Two currencies: the rate and what arrives are asked for. */
const twoCurrencies = computed(
  () =>
    transferAdd.value &&
    form.toAccount !== null &&
    fromCurrency.value !== '' &&
    toCurrency.value !== '' &&
    fromCurrency.value !== toCurrency.value,
);

/** The props of a field that two names of the API stand for. */
function errorOf(first: Field, second: Field) {
  const props = errorProps(second);
  return props.error ? props : errorProps(first);
}

function anyError(): boolean {
  return FIELDS.some((name) => errorProps(name).error);
}

// --- Reading -----------------------------------------------------------------

async function readLists(): Promise<boolean> {
  const [account, category, tag, payee] = await Promise.all([
    api.GET('/api/v1/accounts/'),
    api.GET('/api/v1/categories/options'),
    api.GET('/api/v1/tags/'),
    api.GET('/api/v1/payees/'),
  ]);
  if (!account.data || !category.data || !tag.data || !payee.data) return false;
  accounts.value = account.data;
  categories.value = category.data;
  tags.value = tag.data;
  payees.value = [...payee.data]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map(({ id, name }) => ({ id, name }));
  return true;
}

function payeeOf(id: number | null | undefined, name?: string | null): Payee | null {
  if (id === null || id === undefined) return null;
  return payees.value.find((one) => one.id === id) ?? { id, name: name ?? '' };
}

function emptyForm(): void {
  Object.assign(form, {
    type: 'expense',
    account: null,
    toAccount: null,
    amount: '',
    rate: '',
    toAmount: '',
    description: '',
    notes: '',
    payee: null,
    category: null,
    split: false,
    lines: [],
    date: '',
    tags: [],
  });
}

function fillFrom(row: Transaction): void {
  emptyForm();
  loaded.value = row;
  Object.assign(form, {
    type: row.type,
    account: row.account_id,
    amount: String(row.amount),
    description: row.description ?? '',
    notes: row.notes ?? '',
    payee: payeeOf(row.payee_id, row.payee_name),
    category: row.category_id ?? null,
    date: row.date,
    tags: (row.tags ?? []).map((tag) => tag.id),
  });
  const lines = (row.splits ?? []).map((line) => ({
    category: line.category_id,
    amount: String(line.amount),
    note: line.note,
  }));
  form.split = row.is_split || (props.split === true && row.type !== 'transfer');
  form.lines = form.split ? withTwoLines(lines) : lines;
}

async function readTransaction(id: number): Promise<boolean> {
  const { data } = await api.GET('/api/v1/transactions/{transaction_id}', {
    params: { path: { transaction_id: id } },
  });
  if (data) fillFrom(data);
  return data !== undefined;
}

/** `planned:<id>:<date>`, as the ledger names an upcoming row. */
function occurrence(key: string): { id: number; date: string } | null {
  const [kind, id, date] = key.split(':');
  return kind === 'planned' && id && date ? { id: Number(id), date } : null;
}

async function readPlanned(key: string): Promise<boolean> {
  const wanted = occurrence(key);
  if (wanted === null) return false;
  const { data } = await api.GET('/api/v1/planned-transactions/{pt_id}', {
    params: { path: { pt_id: wanted.id } },
  });
  if (!data) return false;
  emptyForm();
  plannedId.value = data.id;
  Object.assign(form, {
    type: data.type,
    account: data.account_id,
    toAccount: data.target_account_id ?? null,
    amount: String(data.amount),
    description: data.description || data.name,
    payee: payeeOf(data.payee_id),
    category: data.category_id,
    date: wanted.date,
  });
  return true;
}

async function readDefaults(): Promise<boolean> {
  const { data } = await api.GET('/api/v1/session/new-transaction');
  if (!data) return false;
  emptyForm();
  form.account = data.account_id;
  form.date = data.date;
  return true;
}

async function start(): Promise<void> {
  const ready =
    (await readLists()) &&
    (props.transactionId !== undefined
      ? await readTransaction(props.transactionId)
      : props.plannedKey !== undefined
        ? await readPlanned(props.plannedKey)
        : await readDefaults());
  if (!ready) {
    emit('closed');
    return;
  }
  open.value = true;
  if (form.split && !adding.value) {
    await nextTick();
    await splitEditor.value?.focusCategory(0);
  }
}
void start();

watch(open, (now) => {
  if (now) return;
  if (suggestion.value !== null) suggesting.value = true;
  else emit('closed');
});
watch(suggesting, (now) => {
  if (!now) emit('closed');
});

// --- Changing ------------------------------------------------------------------

function withTwoLines(lines: SplitLine[]): SplitLine[] {
  const filled = [...lines];
  while (filled.length < 2) filled.push({ category: null, amount: '', note: '' });
  return filled;
}

const splitEditor = ref<InstanceType<typeof SplitEditor> | null>(null);

function changeType(kind: Kind): void {
  form.type = kind;
  form.category = null;
  if (kind === 'transfer') {
    form.split = false;
    // A transfer between one's own accounts has no counterparty. Cleared, not only
    // hidden, so that a new row never carries one; an edit leaves out the field.
    if (adding.value) form.payee = null;
  }
}

async function toggleSplit(on: boolean): Promise<void> {
  form.split = on;
  if (!on) return;
  form.lines = withTwoLines(form.lines);
  // The editor is there only from the next render on.
  await nextTick();
  await splitEditor.value?.focusCategory(0);
}

/** What the payee was booked to last time, into the fields still empty. */
async function autofill(picked: Payee): Promise<void> {
  if (picked.id === null || transfer.value) return;
  if (!wantsCategory() && form.tags.length > 0) return;
  const { data } = await api.GET('/api/v1/payees/{payee_id}/last-used', {
    params: { path: { payee_id: picked.id }, query: { type: categoryType.value } },
    // A payee never booked before has nothing to give.
    middleware: [onRefusal('not_found', () => undefined)],
  });
  // Another payee may have been picked meanwhile.
  if (!data || form.payee?.id !== picked.id) return;
  const filled = [fillCategory(data.category_id), fillTags(data.tag_ids)];
  const fields = filled.filter((name) => name !== null).join(', ');
  if (fields === '') return;
  Notify.create({
    type: 'info',
    message: t('transactions.payee_autofilled', { fields, payee: picked.name }),
  });
}

/** Into an empty field only, and only one of the row's type. */
function fillCategory(category: number | null = null): string | null {
  if (!wantsCategory() || !categories.value.some((one) => one.id === category)) return null;
  form.category = category;
  return t('common.category');
}

function fillTags(ids: readonly number[] = []): string | null {
  if (form.tags.length > 0 || ids.length === 0) return null;
  form.tags = [...ids];
  return t('transactions.tags');
}

function wantsCategory(): boolean {
  return !form.split && form.category === null;
}

// --- The other side of a transfer, as the API works it out --------------------

/** Which side the member gave: the other one follows it. */
let given: 'rate' | 'to' | null = null;
let quoteTimer: ReturnType<typeof setTimeout> | undefined;
let quoteTurn = 0;
const NUMBER = /^\d+(\.\d+)?$/;

function typedSide(side: 'rate' | 'to'): void {
  given = side;
  requote();
}

function requote(): void {
  clearTimeout(quoteTimer);
  quoteTimer = setTimeout(() => void quote(), 400);
}

async function quote(): Promise<void> {
  if (!twoCurrencies.value || given === null) return;
  const rate = readAmount(form.rate);
  const side = given === 'rate' ? { exchange_rate: rate } : { to_amount: form.toAmount };
  const sideValue = given === 'rate' ? rate : form.toAmount;
  if (!NUMBER.test(form.amount) || !NUMBER.test(sideValue)) return;
  quoteTurn += 1;
  const turn = quoteTurn;
  const { data } = await api.GET('/api/v1/transactions/transfers/quote', {
    params: { query: { amount: form.amount, ...side } },
  });
  if (turn !== quoteTurn || !data) return;
  if (given === 'rate') form.toAmount = String(data.to_amount);
  else form.rate = String(data.exchange_rate);
}

watch(() => form.amount, requote);

// --- What the split lines leave, as the API works it out ------------------------

const balance = shallowRef<Schemas['SplitBalance'] | null>(null);
/** The lines do not add up: saving waits until they do (KAL-SPL-002). */
const unbalanced = computed(
  () =>
    form.split && !transfer.value && (balancePending.value || balance.value?.balanced === false),
);
/** The lines changed since the last answer: "Fill last" and Save wait for the next one. */
const balancePending = ref(false);
let balanceTimer: ReturnType<typeof setTimeout> | undefined;
let balanceTurn = 0;

/** A line without an amount yet counts as nothing; text that is no amount, as no answer. */
function balanceQuery(): Schemas['SplitBalanceRequest'] | null {
  const lines = form.lines.map((line) => (line.amount === '' ? null : line.amount));
  const typed = [form.amount, ...lines.filter((line) => line !== null)];
  return typed.every((text) => NUMBER.test(text)) ? { amount: form.amount, lines } : null;
}

async function rebalance(): Promise<void> {
  balanceTurn += 1;
  const turn = balanceTurn;
  const query = form.split ? balanceQuery() : null;
  if (query === null) {
    balance.value = null;
    balancePending.value = false;
    return;
  }
  const { data } = await api.POST('/api/v1/transactions/split-balance', { body: query });
  if (turn !== balanceTurn) return;
  balance.value = data ?? null;
  balancePending.value = false;
}

watch(
  () => [form.split, form.amount, ...form.lines.map((line) => line.amount)],
  () => {
    clearTimeout(balanceTimer);
    balancePending.value = form.split;
    balanceTimer = setTimeout(() => void rebalance(), 300);
  },
);

// --- Saving ----------------------------------------------------------------------

function payeeBody(): { payee_id: number | null; payee_name: string | null } {
  return {
    payee_id: form.payee?.id ?? null,
    payee_name: form.payee?.id ? null : (form.payee?.name ?? null),
  };
}

function linesBody(): Schemas['TransactionSplitCreate'][] {
  return form.lines.map((line) => ({
    category_id: line.category,
    amount: line.amount,
    note: line.note,
  }));
}

async function addTransfer(): Promise<number[] | null> {
  const { data } = await api.POST('/api/v1/transactions/transfers', {
    body: {
      from_account_id: form.account ?? 0,
      to_account_id: form.toAccount ?? 0,
      amount: form.amount,
      date: form.date,
      description: form.description,
      notes: form.notes,
      ...(twoCurrencies.value
        ? { exchange_rate: readAmount(form.rate) || null, to_amount: form.toAmount || null }
        : {}),
      planned_transaction_id: plannedId.value,
    },
  });
  return data ? [data.outgoing.id, data.incoming.id] : null;
}

async function addOne(): Promise<number[] | null> {
  const { data } = await api.POST('/api/v1/transactions/', {
    body: {
      account_id: form.account ?? 0,
      type: form.type,
      amount: form.amount,
      date: form.date,
      description: form.description,
      notes: form.notes,
      ...payeeBody(),
      category_id: form.split ? null : form.category,
      is_split: form.split,
      splits: form.split ? linesBody() : [],
      tag_ids: form.tags,
      planned_transaction_id: plannedId.value,
      is_internal_transfer: false,
    },
  });
  return data ? [data.id] : null;
}

/** Empty for the next receipt; type, account and date stay. */
function clearForNext(): void {
  Object.assign(form, {
    toAccount: form.type === 'transfer' ? form.toAccount : null,
    amount: '',
    rate: '',
    toAmount: '',
    description: '',
    notes: '',
    payee: null,
    category: null,
    split: false,
    lines: [],
    tags: [],
  });
  plannedId.value = null;
  given = null;
  amountField.value?.$el.querySelector('input')?.focus();
}

async function add(): Promise<boolean> {
  const ids = transferAdd.value ? await addTransfer() : await addOne();
  if (ids === null) return false;
  Notify.create({ type: 'positive', message: t('transactions.saved') });
  emit('saved', ids);
  // The next one starts here: same account, same date until midnight.
  await api.PUT('/api/v1/session/new-transaction', {
    body: { account_id: form.account ?? 0, date: form.date },
  });
  if (!keepOpen) return true;
  clearForNext();
  return false;
}

function changes(row: Transaction): Schemas['TransactionUpdate'] {
  const body: Schemas['TransactionUpdate'] = {
    account_id: form.account ?? 0,
    date: form.date,
    description: form.description,
    notes: form.notes,
    tag_ids: form.tags,
    expected_updated_at: row.updated_at,
  };
  // An amount the member did not touch is not sent: it may have moved meanwhile.
  if (!sameAmount(form.amount, String(row.amount))) body.amount = form.amount;
  if (!row.is_internal_transfer) body.type = form.type;
  if (transfer.value) return { ...body, category_id: null, is_split: false };
  return {
    ...body,
    ...payeeBody(),
    is_split: form.split,
    category_id: form.split ? null : form.category,
    ...(form.split ? { splits: linesBody() } : {}),
  };
}

function staleBy(error: unknown): string | null {
  const body = error as { error?: { params?: { changed_by?: unknown } } } | undefined;
  const by = body?.error?.params?.changed_by;
  return typeof by === 'string' && by !== '' ? by : null;
}

async function edit(row: Transaction): Promise<boolean> {
  let refusedAsStale = false;
  const { data, error, response } = await api.PUT('/api/v1/transactions/{transaction_id}', {
    params: { path: { transaction_id: row.id } },
    body: changes(row),
    middleware: [onRefusal('stale_write', () => (refusedAsStale = true))],
  });
  if (refusedAsStale) {
    stale.value = { by: staleBy(error) };
    return false;
  }
  if (data) {
    Notify.create({ type: 'positive', message: t('transactions.updated') });
    suggestion.value = data.rule_suggestion ?? null;
    emit('saved', [data.id]);
    return true;
  }
  if (response.status !== 404) return false;
  // The row is gone, or what it names: the ledger is old either way.
  emit('saved', []);
  return !anyError();
}

async function save(): Promise<boolean> {
  clear();
  stale.value = null;
  clearTimeout(quoteTimer);
  try {
    return loaded.value === null ? await add() : await edit(loaded.value);
  } finally {
    keepOpen = false;
  }
}

async function reload(): Promise<void> {
  if (props.transactionId === undefined) return;
  clear();
  if (await readTransaction(props.transactionId)) stale.value = null;
}

async function createRule(): Promise<void> {
  const offered = suggestion.value;
  if (offered === null) return;
  const { response } = await api.POST('/api/v1/categorisation-rules/', {
    body: {
      pattern: offered.pattern,
      category_id: offered.category_id,
      match_mode: 'contains',
      is_active: true,
      priority: 0,
    },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('rules.created') });
}

// --- Keys ------------------------------------------------------------------------

const body = ref<HTMLElement | null>(null);
const notesField = ref<{ focus: () => void } | null>(null);
const amountField = ref<{ $el: HTMLElement } | null>(null);

function submitKeepingOpen(): void {
  keepOpen = adding.value;
  body.value?.closest('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    submitKeepingOpen();
  } else if (event.code === 'KeyN' && event.shiftKey && (event.ctrlKey || event.altKey)) {
    event.preventDefault();
    notesField.value?.focus();
  }
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="adding ? t('transactions.add') : t('transactions.edit')"
    :save="save"
    :action="{ label: t('common.save'), disable: unbalanced }"
  >
    <div ref="body" class="txn-form" @keydown="onKey">
      <div v-if="stale" class="txn-stale spa-text-body" data-testid="stale-write" role="alert">
        <q-icon name="sync_problem" color="warning" size="sm" />
        <span class="spa-grow">
          {{
            stale.by
              ? t('transactions.stale_write_by', { name: stale.by })
              : t('transactions.stale_write')
          }}
        </span>
        <q-btn
          flat
          dense
          no-caps
          color="warning"
          :label="t('transactions.stale_reload')"
          @click="reload"
        />
      </div>
      <div v-if="internalTransfer" class="spa-text-body k-muted">
        {{ t('transactions.transfer_edit_note') }}
      </div>
      <q-select
        v-else
        :model-value="form.type"
        :options="kindOptions"
        emit-value
        map-options
        :label="t('common.type')"
        v-bind="errorProps('type')"
        @update:model-value="changeType"
      />
      <q-select
        v-model="form.account"
        :options="accountOptions"
        emit-value
        map-options
        :label="t('common.account')"
        v-bind="errorOf('account_id', 'from_account_id')"
      />
      <q-select
        v-if="transferAdd"
        v-model="form.toAccount"
        :options="accountOptions"
        emit-value
        map-options
        :label="t('transactions.to_account')"
        v-bind="errorProps('to_account_id')"
      />
      <amount-field
        ref="amountField"
        v-model="form.amount"
        :autofocus="adding"
        :label="t('common.amount')"
        v-bind="errorProps('amount')"
      />
      <q-input
        v-model="form.description"
        :label="`${t('common.description')} (${t('common.optional')})`"
        v-bind="errorProps('description')"
      />
      <q-input
        ref="notesField"
        v-model="form.notes"
        type="textarea"
        autogrow
        :label="`${t('transactions.notes')} (${t('common.optional')})`"
        :hint="t('transactions.notes_hint')"
        v-bind="errorProps('notes')"
      />
      <payee-field
        v-if="!transfer"
        v-model="form.payee"
        :payees="payees"
        v-bind="errorOf('payee_id', 'payee_name')"
        @picked="autofill"
      />
      <div v-if="!transfer" class="txn-category">
        <category-picker
          v-if="!form.split"
          v-model="form.category"
          class="spa-grow"
          :options="categories"
          :type="categoryType"
          v-bind="errorProps('category_id')"
        />
        <div v-else class="spa-grow" />
        <div class="txn-split-switch">
          <q-toggle
            :model-value="form.split"
            :label="t('transactions.split')"
            @update:model-value="toggleSplit"
          />
          <div class="spa-text-small k-muted">{{ t('transactions.split_tooltip') }}</div>
        </div>
      </div>
      <q-input
        v-model="form.date"
        type="date"
        stack-label
        :label="t('common.date')"
        v-bind="errorProps('date')"
      />
      <q-select
        v-model="form.tags"
        :options="tagOptions"
        multiple
        use-chips
        clearable
        emit-value
        map-options
        :label="t('transactions.tags')"
        v-bind="errorProps('tag_ids')"
      />
      <div v-if="twoCurrencies" class="txn-fx" data-testid="cross-currency">
        <div class="spa-text-body spa-strong">{{ t('transactions.cross_currency_transfer') }}</div>
        <div class="txn-fx-row">
          <q-input
            v-model="form.rate"
            class="spa-grow"
            inputmode="decimal"
            autocomplete="off"
            :label="t('transactions.exchange_rate_hint', { src: fromCurrency, dst: toCurrency })"
            v-bind="errorProps('exchange_rate')"
            @update:model-value="typedSide('rate')"
          />
          <amount-field
            v-model="form.toAmount"
            class="spa-grow"
            :label="t('transactions.dest_amount', { currency: toCurrency })"
            v-bind="errorProps('to_amount')"
            @update:model-value="typedSide('to')"
          />
        </div>
      </div>
      <split-editor
        v-if="form.split && !transfer"
        ref="splitEditor"
        v-model="form.lines"
        :categories="categories"
        :type="categoryType"
        :balance="balance"
        :pending="balancePending"
        :no-total="form.amount === ''"
        :error="errorProps('splits').errorMessage || undefined"
      />
    </div>
    <template v-if="adding" #actions>
      <q-btn
        outline
        color="primary"
        :label="t('transactions.save_and_add_next')"
        :title="t('transactions.save_and_add_next_hint')"
        @click="submitKeepingOpen"
      />
    </template>
  </form-dialog>
  <confirm-dialog
    v-model="suggesting"
    :title="t('rules.suggest_title')"
    :question="
      suggestion
        ? t('rules.suggest_body', {
            pattern: suggestion.pattern,
            category: suggestion.category_name,
            count: suggestion.match_count,
          })
        : ''
    "
    :action="{ label: t('rules.suggest_create'), icon: 'rule' }"
    @confirm="createRule"
  />
</template>

<style scoped>
.txn-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.txn-stale {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px;
  border-radius: 4px;
  background: var(--k-surface-notice);
}
.txn-category {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.txn-split-switch {
  flex-shrink: 0;
  max-width: 11rem;
  padding-top: 4px;
}
.txn-fx {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--q-primary);
  border-radius: 4px;
}
.txn-fx-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}
</style>
