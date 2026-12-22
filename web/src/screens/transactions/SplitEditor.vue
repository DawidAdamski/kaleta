<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The lines of a split transaction: a category, a note and an amount each.
 *
 * Tab on the last amount adds a line and goes to its category, so a receipt is
 * typed without the mouse. Whether the lines add up is the API's to say.
 */
import { nextTick, useTemplateRef } from 'vue';
import AmountField from '../../components/AmountField.vue';
import CategoryPicker from '../../components/CategoryPicker.vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

export interface SplitLine {
  category: number | null;
  amount: string;
  note: string;
}

type Option = components['schemas']['CategoryOption'];

defineProps<{
  categories: readonly Option[];
  type: Option['type'];
  /** The API's refusal of the lines, when there is one. */
  error?: string | undefined;
}>();
const lines = defineModel<SplitLine[]>({ required: true });
const editor = useTemplateRef<HTMLElement>('editor');

/** An empty line, with the focus in its category. */
async function addLine(): Promise<void> {
  lines.value.push({ category: null, amount: '', note: '' });
  await focusCategory(lines.value.length - 1);
}

async function focusCategory(index: number): Promise<void> {
  await nextTick();
  const rows = editor.value?.querySelectorAll<HTMLElement>('.split-line') ?? [];
  rows[index]?.querySelector<HTMLInputElement>('.split-category input')?.focus();
}

function onAmountKey(event: KeyboardEvent, index: number): void {
  if (event.key !== 'Tab' || event.shiftKey || index !== lines.value.length - 1) return;
  event.preventDefault();
  void addLine();
}

function remove(index: number): void {
  lines.value.splice(index, 1);
}

defineExpose({ focusCategory });
</script>

<template>
  <div ref="editor" class="split-editor" data-testid="split-editor">
    <div v-for="(line, index) in lines" :key="index" class="split-line">
      <category-picker
        v-model="line.category"
        class="split-category"
        :options="categories"
        :type="type"
      />
      <q-input v-model="line.note" class="split-note" :label="t('common.note')" />
      <amount-field
        v-model="line.amount"
        class="split-amount"
        :label="t('common.amount')"
        @keydown="(event: KeyboardEvent) => onAmountKey(event, index)"
      />
      <icon-button
        icon="close"
        color="negative"
        size="sm"
        tabindex="-1"
        :name="t('common.remove')"
        :tooltip="false"
        @click="remove(index)"
      />
    </div>
    <div v-if="error" class="split-error spa-text-small" role="alert">{{ error }}</div>
    <div class="split-foot">
      <q-btn
        flat
        dense
        no-caps
        color="primary"
        icon="add"
        :label="t('transactions.add_split')"
        @click="addLine"
      />
    </div>
  </div>
</template>

<style scoped>
.split-editor {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-top: 12px;
  border-top: 1px solid var(--k-hairline);
}
.split-line {
  display: flex;
  align-items: center;
  gap: 8px;
}
.split-category {
  flex: 1;
  min-width: 0;
}
.split-note,
.split-amount {
  width: 112px;
  flex-shrink: 0;
}
.split-error {
  color: var(--q-negative);
}
.split-foot {
  display: flex;
  justify-content: flex-end;
}
@media (max-width: 599px) {
  .split-line {
    flex-wrap: wrap;
  }
  .split-category {
    flex-basis: 100%;
  }
  .split-note {
    flex: 1;
  }
}
</style>
