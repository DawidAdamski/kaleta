<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 2: next year's budgets, carried from this year's with a per cent per category.
 * The server builds the plan from the year and the per cents at every step, the
 * preview, the diff and the apply, so nothing is held here between them.
 */
import { Notify } from 'quasar';
import { reactive, ref, shallowRef, watch } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import CarryDialog from './CarryDialog.vue';
import { pctText, readPct } from './reviewText';

type Schemas = components['schemas'];

const props = defineProps<{ year: number }>();

const preview = shallowRef<Schemas['CarryPreview'] | null>(null);
/** The per cents the server took, by category id. */
const accepted = shallowRef<Record<string, string>>({});
/** What stands in each field, by category id. */
const texts = reactive<Record<string, string>>({});
const diff = shallowRef<Schemas['BudgetDiffResponse'] | null>(null);
const dialogOpen = ref(false);
const busy = ref(false);

const listening = ref(true);
const { clear, errorProps } = useFieldErrors(
  () => (preview.value?.rows ?? []).map((row) => `adjustments.${row.category_id}`),
  listening,
);

function body(adjustments: Record<string, string>) {
  return { body: { year: props.year, adjustments } };
}

async function load(adjustments: Record<string, string>): Promise<boolean> {
  const { data } = await api.POST('/api/v1/annual-review/carry', body(adjustments));
  if (data === undefined) return false;
  preview.value = data;
  for (const row of data.rows) texts[row.category_id] = pctText(row.pct);
  return true;
}

watch(
  () => props.year,
  async () => {
    accepted.value = {};
    preview.value = null;
    await load({});
  },
  { immediate: true },
);

/** On leaving the field or on Enter: not at each key, which would redraw the row. */
async function change(categoryId: number): Promise<void> {
  const typed = readPct(texts[categoryId] ?? '');
  if (typed === (accepted.value[categoryId] ?? '0')) return;
  const next = { ...accepted.value, [categoryId]: typed };
  clear((name) => name === `adjustments.${categoryId}`);
  if (await load(next)) accepted.value = next;
}

async function review(): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    const { data } = await api.POST('/api/v1/annual-review/carry/diff', body(accepted.value));
    if (data === undefined) return;
    if (data.outcome !== 'changes') {
      Notify.create({ type: 'info', message: t('budget_builder.nothing_to_change') });
      return;
    }
    diff.value = data;
    dialogOpen.value = true;
  } finally {
    busy.value = false;
  }
}

async function apply(): Promise<void> {
  const { data } = await api.POST('/api/v1/annual-review/carry/apply', body(accepted.value));
  if (data === undefined) return;
  Notify.create({
    type: 'positive',
    message: t('annual_review.carried', { next: data.next_year }),
  });
  await load(accepted.value);
}
</script>

<template>
  <q-card flat class="k-surface anr-card">
    <h3 class="spa-text-heading k-heading">
      {{ t('annual_review.step_carry', { next: year + 1 }) }}
    </h3>
    <template v-if="preview">
      <div v-if="preview.rows.length === 0" class="spa-text-body k-muted">
        {{ t('annual_review.carry_empty', { year }) }}
      </div>
      <template v-else>
        <div class="spa-text-body k-muted anr-hint">{{ t('annual_review.carry_hint') }}</div>
        <div class="anr-table">
          <div class="anr-line anr-head spa-text-small spa-strong k-muted">
            <span class="anr-name">{{ t('common.category') }}</span>
            <span class="anr-figure">{{ t('annual_review.planned_this', { year }) }}</span>
            <span class="anr-figure">{{ t('annual_review.adjustment') }}</span>
            <span class="anr-figure">{{
              t('annual_review.planned_next', { year: year + 1 })
            }}</span>
          </div>
          <div
            v-for="row in preview.rows"
            :key="row.category_id"
            class="anr-line spa-text-body"
            :data-testid="`anr-carry-${row.category_id}`"
          >
            <span class="anr-name">{{ row.name }}</span>
            <span class="anr-figure k-mono">{{ figuresText(row.planned) }}</span>
            <q-input
              v-model="texts[row.category_id]"
              class="anr-figure"
              dense
              suffix="%"
              inputmode="decimal"
              autocomplete="off"
              :aria-label="t('annual_review.adjustment_of', { name: row.name })"
              :data-testid="`anr-pct-${row.category_id}`"
              v-bind="errorProps(`adjustments.${row.category_id}`)"
              @blur="change(row.category_id)"
              @keydown.enter.prevent="change(row.category_id)"
            />
            <span class="anr-figure k-mono spa-strong" :data-testid="`anr-next-${row.category_id}`">
              {{ figuresText(row.next_amount) }}
            </span>
          </div>
        </div>
        <div v-if="preview.replaces_plan" class="spa-text-body text-warning">
          {{ t('annual_review.replaces_plan', { next: year + 1 }) }}
        </div>
        <div class="anr-actions">
          <q-btn
            unelevated
            no-caps
            color="primary"
            icon="east"
            :label="t('annual_review.carry_button', { next: year + 1 })"
            :loading="busy"
            @click="review"
          />
        </div>
      </template>
    </template>
  </q-card>
  <carry-dialog v-model="dialogOpen" :diff="diff" :next-year="year + 1" @confirm="apply" />
</template>

<style scoped src="./review.css"></style>
<style scoped>
.anr-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
