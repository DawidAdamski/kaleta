<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One line of the plan: its name, its yearly amount and, for an expense, its category.
 * `field` is where the API names the line's refusals, `variable_lines.2`.
 */
import AmountField from '../../../components/AmountField.vue';
import CategoryPicker from '../../../components/CategoryPicker.vue';
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import type { Line } from './plan';

type Option = components['schemas']['CategoryOption'];
type ErrorProps = { error: true | null; errorMessage: string };

const { categories = undefined } = defineProps<{
  field: string;
  /** The categories to pick from; none for an income line. */
  categories?: readonly Option[] | undefined;
  /** Whether the line may be without a category. */
  optional?: boolean;
  errorProps: (field: string) => ErrorProps;
}>();
const line = defineModel<Line>({ required: true });
defineEmits<{ remove: [] }>();
</script>

<template>
  <div class="bbd-line">
    <q-input
      v-model="line.name"
      class="bbd-line-name"
      dense
      outlined
      :label="t('budget_builder.line_name')"
      v-bind="errorProps(`${field}.name`)"
    />
    <amount-field
      v-model="line.amount"
      class="bbd-line-field"
      dense
      outlined
      :label="t('budget_builder.yearly_amount')"
      v-bind="errorProps(`${field}.amount`)"
    />
    <category-picker
      v-if="categories"
      v-model="line.category_id"
      class="bbd-line-field"
      dense
      outlined
      type="expense"
      :options="categories"
      :clearable="optional"
      v-bind="errorProps(`${field}.category_id`)"
    />
    <icon-button
      icon="delete"
      :name="t('common.delete')"
      :tooltip="false"
      color="negative"
      @click="$emit('remove')"
    />
  </div>
</template>

<style scoped>
.bbd-line {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 8px;
}
.bbd-line-name {
  flex: 2 1 12rem;
  min-width: 0;
}
.bbd-line-field {
  flex: 1 1 9rem;
}
/* On a phone: the name with its delete button, then the amount beside the category. */
@media (max-width: 599px) {
  .bbd-line {
    display: grid;
    grid-template-columns: 1fr 1fr auto;
  }
  .bbd-line-name {
    grid-column: 1 / 3;
  }
  .bbd-line > :last-child {
    grid-row: 1;
    grid-column: 3;
  }
}
</style>
