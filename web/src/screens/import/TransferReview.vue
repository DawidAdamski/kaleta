<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Pairs of rows that look like one transfer between own accounts, over the run's
 * days. One answer at a time: a second click inside the round trip is ignored, so a
 * double click links a pair once (KAL-TRF-004).
 */
import { Notify } from 'quasar';
import { ref, watch } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import { failureText } from './queuedFile';

type Suggestion = components['schemas']['TransferPairSuggestionResponse'];
type Window = components['schemas']['TransferWindow'];

const props = defineProps<{
  window: Window;
  pairingDays: number;
  tolerance: string;
}>();

const suggestions = ref<Suggestion[] | null>(null);
const result = ref('');
/** The server's words when it refused the review; the panel says so, not only a toast. */
const refused = ref('');
let busy = false;

function refusal(error: unknown): string {
  return failureText((error as { error?: Parameters<typeof failureText>[0] } | undefined)?.error);
}

async function load(): Promise<void> {
  const { data, error } = await api.GET('/api/v1/transfer-pairs/suggestions', {
    params: {
      query: {
        date_from: props.window.date_from,
        date_to: props.window.date_to,
        max_days_apart: props.pairingDays,
        amount_tolerance: props.tolerance,
      },
    },
  });
  if (data !== undefined) {
    suggestions.value = data;
  } else {
    suggestions.value = null;
    refused.value = refusal(error);
  }
}

async function once(act: () => Promise<void>): Promise<void> {
  if (busy) return;
  busy = true;
  refused.value = '';
  try {
    await act();
    await load();
  } finally {
    busy = false;
  }
}

function legs(pair: Suggestion): [number, number] {
  return [pair.outgoing.id, pair.incoming.id];
}

const accept = (pair: Suggestion) =>
  once(async () => {
    const { response } = await api.POST('/api/v1/transfer-pairs/', {
      body: { transaction_ids: legs(pair), amount_tolerance: props.tolerance },
    });
    if (response.ok)
      Notify.create({ type: 'positive', message: t('import.transfer_pair_accepted') });
  });

const dismiss = (pair: Suggestion) =>
  once(async () => {
    const { response } = await api.POST('/api/v1/transfer-pairs/dismiss', {
      body: { transaction_ids: legs(pair) },
    });
    if (response.ok) Notify.create({ type: 'info', message: t('import.transfer_pair_dismissed') });
  });

const acceptAll = () =>
  once(async () => {
    const { data, error } = await api.POST('/api/v1/transfer-pairs/accept-all', {
      body: {
        date_from: props.window.date_from,
        date_to: props.window.date_to,
        max_days_apart: props.pairingDays,
        amount_tolerance: props.tolerance,
      },
    });
    if (data === undefined) {
      refused.value = refusal(error);
      return;
    }
    result.value = t('import.linked_pairs', { count: data.linked_count });
    Notify.create({ type: 'positive', message: result.value });
  });

watch(
  () => [props.window.date_from, props.window.date_to],
  () => {
    result.value = '';
    refused.value = '';
    void load();
  },
  { immediate: true },
);
</script>

<template>
  <q-card flat class="k-surface import-card" data-transfer-section>
    <div class="k-card-title">{{ t('import.transfer_section') }}</div>
    <div class="spa-text-body k-muted import-transfer__hint">{{ t('import.transfer_hint') }}</div>
    <div class="import-transfer__pairs" data-transfer-pairs>
      <div v-if="refused" class="spa-text-body k-trend--neg" role="alert" data-transfer-refused>
        {{ refused }}
      </div>
      <div v-if="suggestions !== null && suggestions.length === 0" class="spa-text-body k-muted">
        {{ t('import.transfer_pairs_empty') }}
      </div>
      <div
        v-for="pair in suggestions ?? []"
        :key="`${pair.outgoing.id}-${pair.incoming.id}`"
        class="import-transfer__pair"
        :data-transfer-pair="`${pair.outgoing.id}-${pair.incoming.id}`"
      >
        <div class="import-transfer__legs">
          <div class="spa-text-body spa-strong">
            {{ pair.outgoing.account_name }} → {{ pair.incoming.account_name }}
          </div>
          <div class="spa-text-small k-muted import-transfer__details">
            {{ pair.outgoing.date }} · {{ pair.outgoing.description || '—' }} /
            {{ pair.incoming.date }} · {{ pair.incoming.description || '—' }}
          </div>
        </div>
        <span class="k-amount k-amount--neutral spa-text-body">{{
          moneyText(pair.amount, pair.currency)
        }}</span>
        <q-btn
          flat
          dense
          no-caps
          color="primary"
          icon="link"
          class="spa-text-cell"
          :label="t('import.transfer_pair_accept')"
          data-transfer-accept
          @click="accept(pair)"
        />
        <q-btn
          flat
          dense
          no-caps
          color="grey"
          icon="close"
          class="spa-text-cell"
          :label="t('import.transfer_pair_dismiss')"
          data-transfer-dismiss
          @click="dismiss(pair)"
        />
      </div>
    </div>
    <div class="k-card-footer import-transfer__footer">
      <span class="spa-text-body k-trend--pos import-transfer__result">{{ result }}</span>
      <q-btn
        v-if="(suggestions?.length ?? 0) > 0"
        outline
        no-caps
        color="primary"
        icon="compare_arrows"
        class="spa-text-cell"
        :label="t('import.detect_transfers')"
        data-transfer-accept-all
        @click="acceptAll"
      />
    </div>
  </q-card>
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-transfer__hint {
  margin-bottom: 12px;
}
.import-transfer__pairs {
  max-height: 20rem;
  overflow-y: auto;
}
.import-transfer__pair {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.import-transfer__legs {
  flex: 1;
  min-width: 0;
}
.import-transfer__details {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.import-transfer__footer {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-top: 12px;
  margin-top: 8px;
}
.import-transfer__result {
  flex: 1;
  min-width: 0;
}
</style>
