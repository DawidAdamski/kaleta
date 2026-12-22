<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The payee of a transaction: one of the family's, found by typing, or a name that
 * does not exist yet, which the API matches or creates on save.
 *
 * The model is `{ id, name }`; a typed new name has no id.
 */
import { computed, ref } from 'vue';
import { t } from '../../i18n';

export interface Payee {
  readonly id: number | null;
  readonly name: string;
}

const { payees } = defineProps<{ payees: readonly Payee[] }>();
const payee = defineModel<Payee | null>({ required: true });
const emit = defineEmits<{ picked: [payee: Payee] }>();

const typed = ref('');
/** What stands in the field, typed or filled in. */
const text = ref('');
const shown = computed(() => {
  const wanted = typed.value.toLocaleLowerCase();
  return payees.filter((one) => one.name.toLocaleLowerCase().includes(wanted));
});

function filter(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typed.value = text;
  });
}

/** A name typed in full is the payee of that name, when there is one. */
function create(text: string, done: (item: Payee, mode: 'add-unique') => void): void {
  const name = text.trim();
  if (name === '') return;
  const known = payees.find((one) => one.name.toLocaleLowerCase() === name.toLocaleLowerCase());
  done(known ?? { id: null, name }, 'add-unique');
}

/** A name typed and left with Tab or a click counts, as one confirmed with Enter. */
function commit(): void {
  const name = text.value.trim();
  if (name === '' || name === payee.value?.name) return;
  create(name, (item) => pick(item));
}

function pick(chosen: Payee | null): void {
  payee.value = chosen;
  if (chosen !== null) emit('picked', chosen);
}
</script>

<template>
  <q-select
    :model-value="payee"
    :options="shown"
    option-value="name"
    option-label="name"
    :label="`${t('transactions.payee_field')} (${t('common.optional')})`"
    :hint="t('transactions.payee_hint')"
    clearable
    use-input
    hide-selected
    fill-input
    input-debounce="0"
    new-value-mode="add-unique"
    @filter="filter"
    @new-value="create"
    @input-value="(value: string) => (text = value)"
    @blur="commit"
    @update:model-value="pick"
  />
</template>
