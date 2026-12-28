<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Costs Kaleta proposes from schedules it holds (KAL-IRR-009..011), grouped like the items. */
import { computed } from 'vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { keyText, monthText } from './irregularText';

type Suggestion = components['schemas']['IrregularSuggestion'];

const props = defineProps<{ suggestions: readonly Suggestion[] }>();
defineEmits<{ accept: [Suggestion]; link: [Suggestion]; dismiss: [Suggestion] }>();

const groups = computed(() => {
  const byKey = new Map<string, Suggestion[]>();
  for (const suggestion of props.suggestions) {
    byKey.set(suggestion.group_key, [...(byKey.get(suggestion.group_key) ?? []), suggestion]);
  }
  return [...byKey.entries()].map(([key, rows]) => ({
    key,
    label: rows[0]?.group_label ?? t('irregular_fund.group_other'),
    rows,
  }));
});
</script>

<template>
  <q-card class="k-surface fund-section" flat data-testid="irregular-suggestions">
    <h3 class="k-heading spa-text-heading">{{ t('irregular_fund.suggested_title') }}</h3>
    <div class="spa-text-body k-muted">{{ t('irregular_fund.suggested_hint') }}</div>
    <div class="suggestions-scroll">
      <template v-for="group in groups" :key="group.key">
        <div class="spa-text-body spa-strong suggestions-group">{{ group.label }}</div>
        <div
          v-for="row in group.rows"
          :key="`${row.source_kind}-${row.source_id}`"
          class="suggestion-row"
          :data-testid="`irregular-suggestion-${row.source_kind}-${row.source_id}`"
        >
          <span class="suggestion-name">
            <span class="spa-text-body">{{ row.name }}</span>
            <span class="spa-text-small k-muted">
              {{ keyText(row.evidence.message_key, '', row.evidence.params) }}
            </span>
          </span>
          <span class="spa-text-body">{{ monthText(row.due_month) }}</span>
          <span class="suggestion-figure k-mono">{{ figuresText(row.yearly_amount) }}</span>
          <span class="suggestion-figure k-mono">{{ figuresText(row.monthly_contribution) }}</span>
          <span class="suggestion-actions">
            <q-btn
              flat
              dense
              no-caps
              color="primary"
              :label="t('irregular_fund.suggestion_accept')"
              data-testid="irregular-suggestion-accept"
              @click="$emit('accept', row)"
            />
            <q-btn
              flat
              dense
              no-caps
              :label="t('irregular_fund.suggestion_link')"
              data-testid="irregular-suggestion-link"
              @click="$emit('link', row)"
            />
            <q-btn
              flat
              dense
              no-caps
              color="grey-7"
              :label="t('irregular_fund.suggestion_dismiss')"
              data-testid="irregular-suggestion-dismiss"
              @click="$emit('dismiss', row)"
            />
          </span>
        </div>
      </template>
    </div>
  </q-card>
</template>

<style scoped>
.fund-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 20px;
  border-radius: 12px;
}
.suggestions-group {
  margin-top: 8px;
}
.suggestion-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 128px 128px 128px auto;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-bottom: 1px solid var(--k-border);
}
.suggestion-name {
  display: flex;
  flex-direction: column;
  overflow-wrap: anywhere;
}
.suggestion-figure {
  text-align: right;
}
.suggestion-actions {
  display: flex;
  flex-wrap: nowrap;
  gap: 4px;
}
@media (max-width: 899px) {
  .suggestion-row {
    grid-template-columns: minmax(0, 1fr) auto auto;
  }
  .suggestion-row > :nth-child(2),
  .suggestion-row > :nth-child(3) {
    display: none;
  }
  .suggestion-actions {
    grid-column: 1 / -1;
    flex-wrap: wrap;
  }
}
</style>
