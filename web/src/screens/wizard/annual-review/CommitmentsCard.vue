<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 3: each subscription and irregular-fund item, kept, adjusted or dropped.
 * "Keep" only marks the row on this page and saves nothing, as the page says.
 * "Drop" asks first.
 */
import { Notify } from 'quasar';
import { reactive, ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import AdjustForm from './AdjustForm.vue';

type Commitment = components['schemas']['Commitment'];

const { items: rows, failed, reload } = useList(() => api.GET('/api/v1/annual-review/commitments'));

const kept = reactive(new Set<string>());
const subject = shallowRef<Commitment | null>(null);
const adjustOpen = ref(false);
const dropOpen = ref(false);

function name(row: Commitment): string {
  return `${row.kind}-${row.id}`;
}

function adjust(row: Commitment): void {
  subject.value = row;
  adjustOpen.value = true;
}

function askToDrop(row: Commitment): void {
  subject.value = row;
  dropOpen.value = true;
}

async function drop(): Promise<void> {
  const row = subject.value;
  if (row === null) return;
  const { response } = await api.DELETE(
    '/api/v1/annual-review/commitments/{kind}/{commitment_id}',
    { params: { path: { kind: row.kind, commitment_id: row.id } } },
  );
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('annual_review.dropped', { name: row.name }) });
  }
  await reload();
}
</script>

<template>
  <q-card flat class="k-surface anr-card">
    <h3 class="spa-text-heading k-heading">{{ t('annual_review.step_commitments') }}</h3>
    <load-failed v-if="rows === null && failed" @retry="reload" />
    <template v-else-if="rows">
      <div v-if="rows.length === 0" class="spa-text-body k-muted">
        {{ t('annual_review.commitments_empty') }}
      </div>
      <template v-else>
        <div class="spa-text-body k-muted anr-hint">
          {{ t('annual_review.commitments_hint') }} {{ t('annual_review.keep_hint') }}
        </div>
        <div class="anr-table">
          <div
            v-for="row in rows"
            :key="name(row)"
            class="anr-line spa-text-body"
            :data-testid="`anr-commitment-${name(row)}`"
          >
            <span class="anr-name">{{ row.name }}</span>
            <span class="anr-kind spa-text-body k-muted">
              {{ t(`annual_review.kind_${row.kind}`) }}
            </span>
            <span class="anr-figure k-mono">
              {{ t('annual_review.per_year', { amount: figuresText(row.yearly) }) }}
            </span>
            <span v-if="kept.has(name(row))" class="spa-text-small text-positive">
              {{ t('annual_review.kept') }}
            </span>
            <span class="anr-buttons">
              <q-btn
                flat
                dense
                no-caps
                color="primary"
                :label="t('annual_review.keep')"
                @click="kept.add(name(row))"
              />
              <q-btn
                flat
                dense
                no-caps
                color="primary"
                :label="t('annual_review.adjust')"
                @click="adjust(row)"
              />
              <q-btn
                flat
                dense
                no-caps
                color="negative"
                :label="t('annual_review.drop')"
                @click="askToDrop(row)"
              />
            </span>
          </div>
        </div>
      </template>
    </template>
  </q-card>
  <adjust-form v-model="adjustOpen" :commitment="subject" @changed="reload" />
  <confirm-dialog
    v-model="dropOpen"
    :title="t('annual_review.confirm_drop_title')"
    :question="
      subject?.kind === 'subscription'
        ? t('annual_review.confirm_drop_subscription', { name: subject.name })
        : t('annual_review.confirm_drop_item', { name: subject?.name ?? '' })
    "
    :action="{ label: t('annual_review.drop'), icon: 'delete' }"
    @confirm="drop"
  />
</template>

<style scoped src="./review.css"></style>
<style scoped>
.anr-buttons {
  display: flex;
  flex: none;
  gap: 4px;
}
</style>
