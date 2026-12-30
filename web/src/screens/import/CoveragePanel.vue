<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Which accounts want a new statement, and the latest imports. The accounts come in
 * the API's activity order: no activity first, then the oldest.
 */
import type { components } from '../../generated/api';
import { accountStaleDays } from '../../generated/shared';
import { t } from '../../i18n';

defineProps<{
  accounts: readonly components['schemas']['AccountActivityResponse'][] | null;
  runs: readonly components['schemas']['ImportRunResponse'][] | null;
}>();

/** `2026-05-04T10:20:00+00:00` as the old page wrote it: `2026-05-04 10:20`. */
function when(stamp: string | null | undefined): string {
  return stamp ? stamp.slice(0, 16).replace('T', ' ') : '—';
}
</script>

<template>
  <div class="import-coverage">
    <q-card flat class="k-surface import-coverage__card">
      <div class="k-card-title">{{ t('import.coverage_heading') }}</div>
      <div class="spa-text-small k-muted">{{ t('import.coverage_hint') }}</div>
      <div class="import-coverage__row import-coverage__head k-muted k-eyebrow">
        <span class="import-coverage__name">{{ t('common.name') }}</span>
        <span class="import-coverage__date">{{ t('import.coverage_last_activity') }}</span>
        <span class="import-coverage__last">{{ t('import.coverage_last_import') }}</span>
      </div>
      <div v-if="accounts !== null && accounts.length === 0" class="spa-text-body k-muted">
        {{ t('accounts.no_accounts') }}
      </div>
      <div v-for="account in accounts ?? []" :key="account.id" class="import-coverage__row">
        <span class="import-coverage__name spa-text-body spa-strong">
          <span class="import-coverage__text">{{ account.name }}</span>
          <q-badge v-if="account.stale" outline class="k-stale-badge spa-text-small">
            {{ t('import.coverage_stale') }}
            <q-tooltip>{{ t('import.coverage_stale_hint', { days: accountStaleDays }) }}</q-tooltip>
          </q-badge>
        </span>
        <span class="import-coverage__date spa-text-small k-mono">{{
          account.newest_transaction_date ?? '—'
        }}</span>
        <span
          v-if="account.last_import_filename"
          class="import-coverage__last import-coverage__text spa-text-small"
          >{{
            t('import.coverage_last_import_value', {
              filename: account.last_import_filename,
              when: when(account.last_import_at),
            })
          }}</span
        >
        <span v-else class="import-coverage__last spa-text-small k-muted">{{
          t('import.coverage_never')
        }}</span>
      </div>
    </q-card>
    <q-expansion-item
      default-opened
      icon="history"
      class="k-surface import-coverage__card spa-text-body"
      :label="t('import.history_heading')"
    >
      <div v-if="runs !== null && runs.length === 0" class="spa-text-body k-muted">
        {{ t('import.history_empty') }}
      </div>
      <div v-for="run in runs ?? []" :key="run.id" class="spa-text-body import-coverage__run">
        {{
          t('import.history_row', {
            when: when(run.created_at),
            filename: run.filename,
            account: run.account_name,
            imported: run.imported_count,
            skipped: run.skipped_count,
          })
        }}
      </div>
    </q-expansion-item>
  </div>
</template>

<style scoped>
.import-coverage {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.import-coverage__card {
  border-radius: 12px;
  padding: 16px;
}
.import-coverage__row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px;
  border-bottom: 1px solid var(--k-hairline);
}
.import-coverage__head {
  padding: 4px 8px;
  margin-top: 8px;
}
.import-coverage__name {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}
.import-coverage__text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.import-coverage__date {
  width: 9rem;
}
.import-coverage__last {
  flex: 1;
  min-width: 0;
}
.import-coverage__run {
  padding: 4px 0;
}
</style>
