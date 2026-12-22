<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * An amount of money. The model is what the API takes: a string with a decimal dot,
 * or the text as typed when that is no amount, which the API then refuses at the field.
 *
 * It accepts what `readAmount` reads, and shows the amount with two places once the
 * member leaves the field. With `signed` it may be below zero.
 */
import { ref, watch } from 'vue';
import { amountText, readAmount } from '../money';

defineProps<{ signed?: boolean }>();
const amount = defineModel<string>({ required: true });
const text = ref(amountText(amount.value));

/** Only for a value from outside: what is being typed must not change under the hand. */
watch(amount, (now) => {
  if (now !== readAmount(text.value)) text.value = amountText(now);
});

function typed(value: string | number | null): void {
  text.value = String(value ?? '');
  amount.value = readAmount(text.value);
}
</script>

<template>
  <!-- The phone's keypad for decimals has no minus sign. -->
  <q-input
    :model-value="text"
    :inputmode="signed ? 'text' : 'decimal'"
    autocomplete="off"
    @update:model-value="typed"
    @blur="text = amountText(amount)"
  />
</template>
