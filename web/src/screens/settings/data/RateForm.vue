<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a rate for the member's currency: 1 of a foreign currency is so much of it on
 * a day, with its inverse unless the member says no. Refusals land at their field.
 */
import { Notify } from 'quasar';
import { reactive } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

const props = defineProps<{ overview: components['schemas']['CurrencyRatesOverview'] }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['from_currency', 'rate', 'date'] as const;
const form = reactive({ from_currency: '', rate: '', date: '', also_inverse: true });
const { clear, errorProps } = useFieldErrors(FIELDS, open);

/** Today on the member's own calendar, as the date field writes it. */
function today(): string {
  const now = new Date();
  const pad = (part: number): string => String(part).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function reset(): void {
  clear();
  Object.assign(form, {
    from_currency: props.overview.form_from_currency,
    rate: '',
    date: today(),
    also_inverse: true,
  });
}

/**
 * The rate as the API takes it: `4,10` as Polish is typed is 4.10. A rate has up to
 * six places, so a comma is never a thousands separator here; the API rounds to six.
 */
function rateText(typed: string): string {
  const written = typed.replace(/\s/g, '');
  return /^\d*,\d*$/.test(written) ? written.replace(',', '.') : written;
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/currency-rates', {
    body: { ...form, rate: rateText(form.rate), to_currency: props.overview.default_currency },
  });
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('settings.rate_saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('settings.add_rate')"
    :width="384"
    :save="save"
    @reset="reset"
  >
    <q-select
      v-model="form.from_currency"
      :options="overview.form_currencies"
      :label="t('settings.rate_from_currency')"
      v-bind="errorProps('from_currency')"
    />
    <q-input
      v-model="form.rate"
      inputmode="decimal"
      autocomplete="off"
      class="k-mono"
      :label="t('settings.rate_value')"
      v-bind="errorProps('rate')"
    />
    <q-input
      v-model="form.date"
      type="date"
      stack-label
      :label="t('common.date')"
      v-bind="errorProps('date')"
    />
    <q-checkbox v-model="form.also_inverse" :label="t('settings.also_store_inverse')" />
  </form-dialog>
</template>
