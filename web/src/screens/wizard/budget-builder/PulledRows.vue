<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Rows another page owns, read-only here, with a way to that page. */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { useLinkTo } from './links';

type Pulled = components['schemas']['PulledLine'];

defineProps<{ rows: readonly Pulled[] }>();
const linkTo = useLinkTo();
</script>

<template>
  <div v-if="rows.length" class="bbd-pulled">
    <div class="spa-text-small k-muted bbd-pulled-heading">
      {{ t('budget_builder.pulled_heading') }}
    </div>
    <div
      v-for="row in rows"
      :key="`${row.source_kind}-${row.source_id}`"
      class="bbd-pulled-row spa-text-body"
    >
      <q-icon name="lock_outline" size="0.9rem" class="k-muted" />
      <q-badge outline color="grey-6" class="spa-text-small">
        {{ t(`budget_builder.source_${row.source_kind}`) }}
      </q-badge>
      <span class="spa-grow bbd-pulled-label">{{ row.label }}</span>
      <span class="spa-text-small k-muted bbd-pulled-month">
        {{
          t('budget_builder.pulled_monthly', {
            amount: figuresText(row.monthly_amount),
            cadence: row.cadence,
          })
        }}
      </span>
      <span class="bbd-pulled-year">{{ figuresText(row.yearly_amount) }}</span>
      <icon-button
        v-if="row.href"
        icon="open_in_new"
        :name="t('budget_builder.pulled_edit')"
        size="sm"
        color="primary"
        v-bind="linkTo(row.href)"
      />
    </div>
  </div>
</template>

<style scoped>
.bbd-pulled {
  display: flex;
  flex-direction: column;
}
.bbd-pulled-heading {
  margin-top: 4px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.bbd-pulled-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
}
.bbd-pulled-label {
  min-width: 8rem;
  overflow-wrap: anywhere;
}
.bbd-pulled-month {
  width: 10rem;
  text-align: right;
}
.bbd-pulled-year {
  width: 6rem;
  text-align: right;
}
</style>
