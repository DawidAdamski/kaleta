<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a subscription, or edits the one it is given. An edit sends only the fields the
 * member changed, so what the form does not show (the payee) stays. Filed under another
 * category, the form asks the API how many past charges would follow, and hands that on.
 */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { sameAmount } from '../../../money';

type Schemas = components['schemas'];
type Sub = Schemas['SubscriptionPanelItem'];
export interface Refile {
  readonly sub: Sub;
  readonly categoryId: number;
  readonly charges: number;
}

const props = defineProps<{
  sub: Sub | null;
  categories: readonly Schemas['SubscriptionCategoryOption'][];
  windowDays: number;
}>();
const emit = defineEmits<{ changed: []; refile: [refile: Refile] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = [
  'name',
  'amount',
  'cadence_days',
  'first_seen_at',
  'next_expected_at',
  'category_id',
  'url',
  'notes',
  'auto_renew',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
/** The cadence a new subscription starts with: monthly. */
const START_CADENCE = 30;

const form = reactive({
  name: '',
  amount: '',
  cadence: String(START_CADENCE),
  firstSeen: '',
  nextExpected: '',
  category: null as number | null,
  url: '',
  notes: '',
  autoRenew: true,
});

const categoryOptions = computed(() =>
  props.categories.map((option) => ({ value: option.id, label: option.label })),
);

function reset(): void {
  clear();
  const sub = props.sub;
  Object.assign(
    form,
    sub === null
      ? {
          name: '',
          amount: '',
          cadence: String(START_CADENCE),
          firstSeen: '',
          nextExpected: '',
          category: null,
          url: '',
          notes: '',
          autoRenew: true,
        }
      : {
          name: sub.name,
          amount: String(sub.amount),
          cadence: String(sub.cadence_days),
          firstSeen: sub.first_seen_at ?? '',
          nextExpected: sub.next_expected_at ?? '',
          category: sub.category_id ?? null,
          url: sub.url ?? '',
          notes: sub.notes ?? '',
          autoRenew: sub.auto_renew,
        },
  );
}

/** Empty is the API's default of 30; what is no whole number it refuses at the field. */
function cadence(): number | null {
  const text = String(form.cadence).trim();
  return text === '' ? null : Number(text);
}

function whole() {
  return {
    name: form.name,
    amount: form.amount,
    cadence_days: cadence(),
    first_seen_at: form.firstSeen || null,
    next_expected_at: form.nextExpected || null,
    category_id: form.category,
    url: form.url,
    notes: form.notes,
    auto_renew: form.autoRenew,
  };
}

/** What differs from the subscription as it was read: only that is sent. */
function changes(sub: Sub) {
  const all = whole();
  const was = {
    name: sub.name,
    cadence_days: sub.cadence_days,
    first_seen_at: sub.first_seen_at ?? null,
    next_expected_at: sub.next_expected_at ?? null,
    category_id: sub.category_id ?? null,
    url: sub.url ?? '',
    notes: sub.notes ?? '',
    auto_renew: sub.auto_renew,
  };
  const body: Partial<ReturnType<typeof whole>> = {};
  for (const [key, value] of Object.entries(was)) {
    const name = key as keyof typeof was;
    if (all[name] !== value) Object.assign(body, { [name]: all[name] });
  }
  if (!sameAmount(form.amount, String(sub.amount))) body.amount = form.amount;
  return body;
}

const errored = computed(() => FIELDS.some((name) => errorProps(name).error));

/** A new subscription. A cadence left empty is the one the form opened with. */
async function create(): Promise<boolean> {
  const body = { ...whole(), cadence_days: cadence() ?? START_CADENCE };
  const { response } = await api.POST('/api/v1/subscriptions/', { body });
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('subscriptions.saved') });
  emit('changed');
  return true;
}

/** Filed under another category: how many past charges would follow? */
async function chargesToMove(sub: Sub, categoryId: number): Promise<number> {
  const { data } = await api.GET('/api/v1/subscriptions/{sub_id}/refile', {
    params: {
      path: { sub_id: sub.id },
      query: { category_id: categoryId, window_days: props.windowDays },
    },
  });
  return data?.charges ?? 0;
}

async function edit(sub: Sub): Promise<boolean> {
  const body = changes(sub);
  const { response } = await api.PUT('/api/v1/subscriptions/{sub_id}', {
    params: { path: { sub_id: sub.id } },
    body,
  });
  // 404: the subscription went meanwhile; there is nothing left to edit.
  if (!response.ok && (response.status !== 404 || errored.value)) return false;
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('subscriptions.saved') });
    const categoryId = body.category_id;
    const charges = typeof categoryId === 'number' ? await chargesToMove(sub, categoryId) : 0;
    if (typeof categoryId === 'number' && charges > 0) {
      emit('refile', { sub, categoryId, charges });
      return true;
    }
  }
  emit('changed');
  return true;
}

function save(): Promise<boolean> {
  clear();
  return props.sub === null ? create() : edit(props.sub);
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="
      sub === null ? t('subscriptions.dialog_title_new') : t('subscriptions.dialog_title_edit')
    "
    :save="save"
    @reset="reset"
  >
    <q-input
      v-model="form.name"
      :label="t('subscriptions.field_name')"
      v-bind="errorProps('name')"
    />
    <div class="subs-pair">
      <amount-field
        v-model="form.amount"
        class="spa-grow"
        :label="t('subscriptions.field_amount')"
        v-bind="errorProps('amount')"
      />
      <q-input
        v-model="form.cadence"
        class="spa-grow"
        type="number"
        min="1"
        max="400"
        step="1"
        inputmode="numeric"
        :label="t('subscriptions.field_cadence')"
        v-bind="errorProps('cadence_days')"
      />
    </div>
    <div class="spa-text-body k-muted">{{ t('subscriptions.field_cadence_hint') }}</div>
    <div class="subs-pair">
      <q-input
        v-model="form.firstSeen"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('subscriptions.field_first_seen')"
        v-bind="errorProps('first_seen_at')"
      />
      <q-input
        v-model="form.nextExpected"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('subscriptions.field_next_expected')"
        v-bind="errorProps('next_expected_at')"
      />
    </div>
    <q-select
      v-if="categoryOptions.length"
      v-model="form.category"
      :options="categoryOptions"
      emit-value
      map-options
      clearable
      :label="t('subscriptions.field_category')"
      v-bind="errorProps('category_id')"
    />
    <q-input v-model="form.url" :label="t('subscriptions.field_url')" v-bind="errorProps('url')" />
    <q-input
      v-model="form.notes"
      type="textarea"
      autogrow
      rows="3"
      :label="t('subscriptions.field_notes')"
      v-bind="errorProps('notes')"
    />
    <q-checkbox v-model="form.autoRenew" :label="t('subscriptions.field_auto_renew')" />
  </form-dialog>
</template>

<style scoped>
.subs-pair {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
@media (max-width: 599px) {
  .subs-pair {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
