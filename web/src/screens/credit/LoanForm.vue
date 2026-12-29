<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a loan with a new credit account that owes its principal. A loan without a
 * start date starts today; that, and what may be saved, is the API's to say.
 */
import { Notify } from 'quasar';
import { reactive } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import { t } from '../../i18n';
import { wholeNumber } from './creditText';

const FIELDS = ['name', 'principal', 'apr', 'term_months', 'start_date'] as const;

const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({ name: '', principal: '0', apr: '0', term: '60', start: '' });

function reset(): void {
  clear();
  Object.assign(form, { name: '', principal: '0', apr: '0', term: '60', start: '' });
}

async function save(): Promise<boolean> {
  clear();
  const { data } = await api.POST('/api/v1/credit/loans', {
    body: {
      name: form.name,
      principal: form.principal,
      apr: form.apr,
      term_months: wholeNumber(form.term),
      start_date: form.start || null,
    },
  });
  if (data === undefined) return false;
  Notify.create({ type: 'positive', message: t('credit.loan_saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="t('credit.new_loan_title')" :save="save" @reset="reset">
    <q-input v-model="form.name" :label="t('credit.field_name')" v-bind="errorProps('name')" />
    <div class="loan-pair">
      <amount-field
        v-model="form.principal"
        class="spa-grow"
        :label="t('credit.field_principal')"
        v-bind="errorProps('principal')"
      />
      <amount-field
        v-model="form.apr"
        class="spa-grow"
        :label="t('credit.field_apr')"
        v-bind="errorProps('apr')"
      />
    </div>
    <div class="loan-pair">
      <q-input
        v-model="form.term"
        class="spa-grow"
        type="number"
        min="1"
        max="600"
        step="1"
        inputmode="numeric"
        :label="t('credit.field_term_months')"
        v-bind="errorProps('term_months')"
      />
      <q-input
        v-model="form.start"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('credit.field_start_date')"
        v-bind="errorProps('start_date')"
      />
    </div>
  </form-dialog>
</template>

<style scoped>
.loan-pair {
  display: flex;
  gap: 8px;
}
</style>
