<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Exchange rates of the pairs that end in the member's currency: the family's own,
 * which it may delete, and the instance's NBP rates, which it may not. Which rows
 * those are, and what the add form offers, the API says.
 */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import IconButton from '../../../components/IconButton.vue';
import DataCard from './DataCard.vue';
import { useSessionStore } from '../../../stores/session';
import { t } from '../../../i18n';
import RateForm from './RateForm.vue';

const currency = useSessionStore().current().currency;
const { value: overview, reload } = useAnswer(() =>
  api.GET('/api/v1/currency-rates', { params: { query: { currency } } }),
);
const adding = ref(false);
const fetching = ref(false);

async function remove(id: number): Promise<void> {
  await api.DELETE('/api/v1/currency-rates/{rate_id}', { params: { path: { rate_id: id } } });
  // Deleted, or gone meanwhile: either way the list is read again.
  await reload();
}

async function fetchNbp(): Promise<void> {
  if (fetching.value) return;
  fetching.value = true;
  try {
    const { data } = await api.POST('/api/v1/currency-rates/nbp');
    if (data === undefined) return;
    Notify.create({
      type: 'positive',
      message: t('settings.nbp_fetch_done', {
        count: data.currencies_stored,
        date: data.effective_date,
      }),
    });
    await reload();
  } finally {
    fetching.value = false;
  }
}
</script>

<template>
  <data-card
    icon="swap_horiz"
    :title="t('settings.exchange_rates')"
    :hint="t('settings.exchange_rates_hint')"
  >
    <template v-if="overview !== null">
      <p
        v-if="overview.rates.length === 0 && overview.foreign_currencies.length === 0"
        class="spa-text-body k-muted"
      >
        {{ t('settings.no_foreign_accounts') }}
      </p>
      <p v-else-if="overview.rates.length === 0" class="spa-text-body k-muted">
        {{ t('settings.no_rates_yet') }}
      </p>
      <q-markup-table v-else flat dense class="k-table">
        <thead>
          <tr>
            <th class="text-left">{{ t('common.date') }}</th>
            <th class="text-left">{{ t('settings.rate_pair') }}</th>
            <th class="text-right">{{ t('settings.rate_value') }}</th>
            <th class="text-left">{{ t('settings.rate_source') }}</th>
            <th :aria-label="t('common.actions')" />
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in overview.rates" :key="row.key" class="spa-text-cell">
            <td class="k-mono">{{ row.date }}</td>
            <td>{{ `1 ${row.from_currency} = ? ${row.to_currency}` }}</td>
            <td class="k-mono text-right">{{ row.rate }}</td>
            <td>
              {{ t(row.deletable ? 'settings.rate_source_family' : 'settings.rate_source_nbp') }}
            </td>
            <td class="text-right">
              <icon-button
                v-if="row.deletable"
                icon="delete"
                color="negative"
                :name="t('common.delete')"
                @click="remove(row.id)"
              />
            </td>
          </tr>
        </tbody>
      </q-markup-table>
    </template>

    <div class="data-actions">
      <q-btn
        flat
        color="primary"
        icon="add"
        :label="t('settings.add_rate')"
        @click="adding = true"
      />
      <q-btn
        outline
        color="primary"
        icon="cloud_download"
        :label="t('settings.nbp_fetch')"
        :loading="fetching"
        @click="fetchNbp"
      />
    </div>
    <p class="spa-text-small k-muted">{{ t('settings.nbp_hint') }}</p>

    <rate-form v-if="overview !== null" v-model="adding" :overview="overview" @changed="reload" />
  </data-card>
</template>
