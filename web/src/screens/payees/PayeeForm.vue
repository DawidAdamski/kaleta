<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Adds a payee, or edits the one it is given. What may be saved is the API's to say. */
import { Notify } from 'quasar';
import { reactive, ref, watch } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

const props = defineProps<{ payee: components['schemas']['PayeeResponse'] | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const CONTACT = ['website', 'address', 'city', 'country', 'phone', 'email'] as const;
const FIELDS = ['name', ...CONTACT, 'notes'] as const;
const form = reactive({
  name: '',
  website: '',
  address: '',
  city: '',
  country: '',
  phone: '',
  email: '',
  notes: '',
});
const contactOpen = ref(false);
const { clear, errorProps } = useFieldErrors(FIELDS, open);

/** A refusal must not land in a part of the form that is folded away. */
watch(
  () => CONTACT.some((name) => errorProps(name).error),
  (refused) => {
    if (refused) contactOpen.value = true;
  },
);

function reset(): void {
  clear();
  contactOpen.value = false;
  for (const name of FIELDS) form[name] = props.payee?.[name] ?? '';
}

function send() {
  const body = { ...form };
  return props.payee === null
    ? api.POST('/api/v1/payees/', { body })
    : api.PUT('/api/v1/payees/{payee_id}', {
        params: { path: { payee_id: props.payee.id } },
        body,
      });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.payee === null ? t('payees.created') : t('payees.updated');
  const { response } = await send();
  // 404: the payee was deleted or merged meanwhile, so there is nothing left to edit.
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    restyled
    :title="payee === null ? t('payees.add') : t('payees.edit')"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" autofocus :label="t('payees.name')" v-bind="errorProps('name')" />
    <q-expansion-item
      v-model="contactOpen"
      icon="contact_page"
      :label="t('payees.contact_details')"
    >
      <div class="payee-contact">
        <q-input
          v-model="form.website"
          :label="t('payees.website')"
          v-bind="errorProps('website')"
        />
        <div class="payee-pair">
          <q-input
            v-model="form.address"
            class="spa-grow"
            :label="t('payees.address')"
            v-bind="errorProps('address')"
          />
          <q-input
            v-model="form.city"
            class="payee-city"
            :label="t('payees.city')"
            v-bind="errorProps('city')"
          />
        </div>
        <div class="payee-pair">
          <q-input
            v-model="form.country"
            class="spa-grow"
            :label="t('payees.country')"
            v-bind="errorProps('country')"
          />
          <q-input
            v-model="form.phone"
            class="spa-grow"
            :label="t('payees.phone')"
            v-bind="errorProps('phone')"
          />
        </div>
        <q-input v-model="form.email" :label="t('payees.email')" v-bind="errorProps('email')" />
      </div>
    </q-expansion-item>
    <q-input
      v-model="form.notes"
      type="textarea"
      rows="3"
      autogrow
      :label="t('payees.notes')"
      :placeholder="t('payees.notes_hint')"
      v-bind="errorProps('notes')"
    />
  </form-dialog>
</template>

<style scoped>
.payee-contact {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
}
.payee-pair {
  display: flex;
  gap: 8px;
}
.payee-city {
  width: 128px;
}
</style>
