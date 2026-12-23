<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The budget rows Apply would add or change, and the question whether to apply. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

type Diff = components['schemas']['BudgetDiffResponse'];
type Entry = components['schemas']['BudgetDiffEntry'];

const { diff } = defineProps<{ diff: Diff | null; year: number }>();
const emit = defineEmits<{ confirm: [] }>();
const open = defineModel<boolean>({ required: true });

function month(entry: Entry): string {
  return String(entry.month).padStart(2, '0');
}

/** Once: the button is still there for the second half of a double click. */
function confirm(): void {
  if (!open.value) return;
  open.value = false;
  emit('confirm');
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('budget_builder.diff_title')">
    <q-card class="bbd-diff">
      <h2 class="spa-text-heading">{{ t('budget_builder.diff_title') }}</h2>
      <template v-if="diff">
        <div class="spa-text-body k-muted">
          {{
            t('budget_builder.diff_summary', {
              added: diff.added.length,
              updated: diff.updated.length,
              unchanged: diff.unchanged_count,
            })
          }}
        </div>
        <div class="bbd-diff-list">
          <template v-if="diff.added.length">
            <div class="spa-text-small spa-strong k-muted bbd-diff-head">
              {{ t('budget_builder.diff_added_header') }}
            </div>
            <div
              v-for="entry in diff.added"
              :key="`a-${entry.category_id}-${entry.month}`"
              class="spa-text-body"
            >
              {{
                t('budget_builder.diff_added_entry', {
                  category: entry.category_name,
                  month: month(entry),
                  year,
                  amount: figuresText(entry.proposed),
                })
              }}
            </div>
          </template>
          <template v-if="diff.updated.length">
            <div class="spa-text-small spa-strong k-muted bbd-diff-head">
              {{ t('budget_builder.diff_updated_header') }}
            </div>
            <div
              v-for="entry in diff.updated"
              :key="`u-${entry.category_id}-${entry.month}`"
              class="spa-text-body"
            >
              {{
                t('budget_builder.diff_updated_entry', {
                  category: entry.category_name,
                  month: month(entry),
                  year,
                  current: figuresText(entry.current ?? '0.00'),
                  proposed: figuresText(entry.proposed),
                })
              }}
            </div>
          </template>
        </div>
      </template>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
        <q-btn
          unelevated
          color="primary"
          icon="check"
          :label="t('budget_builder.apply_confirm')"
          @click="confirm"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.bbd-diff {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 560px;
  max-width: 100%;
  padding: 16px;
}
.bbd-diff-list {
  max-height: 320px;
  margin-top: 8px;
  overflow: auto;
}
.bbd-diff-head {
  margin-top: 8px;
  text-transform: uppercase;
}
</style>
