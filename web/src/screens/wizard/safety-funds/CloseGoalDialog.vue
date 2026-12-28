<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Closes a goal (KAL-GOL-004): it moves to the archive, its balance to another account
 * or nowhere. The API names the account its money came from (`release_account_id`).
 */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { otherAccounts } from './fundText';

type Schemas = components['schemas'];

const props = defineProps<{
  fund: Schemas['ReserveFundCard'] | null;
  accounts: readonly Schemas['AccountResponse'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

/** 0: keep the money where it is. */
const KEEP = 0;
const FIELDS = ['release_to_account_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const target = ref<number>(KEEP);
const options = computed(() => [
  { value: KEEP, label: t('safety_funds.release_keep') },
  ...otherAccounts(props.accounts, props.fund),
]);

function reset(): void {
  clear();
  const suggested = props.fund?.release_account_id ?? KEEP;
  target.value = options.value.some((option) => option.value === suggested) ? suggested : KEEP;
}

async function save(): Promise<boolean> {
  const fund = props.fund;
  if (fund === null) return true;
  clear();
  const { response } = await api.POST('/api/v1/reserve-funds/{fund_id}/close', {
    params: { path: { fund_id: fund.id } },
    body: {
      release_to_account_id: target.value === KEEP ? null : target.value,
      description: t('safety_funds.release_description', { name: fund.name }),
    },
  });
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message: t('safety_funds.closed_msg') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('safety_funds.close_title', { name: fund?.name ?? '' })"
    :save="save"
    :width="440"
    :action="{ label: t('safety_funds.close_goal'), icon: 'check_circle' }"
    @reset="reset"
  >
    <div class="spa-text-body k-muted">
      {{ t('safety_funds.close_body', { amount: figuresText(fund?.current_balance ?? '0') }) }}
    </div>
    <q-select
      v-model="target"
      :options="options"
      emit-value
      map-options
      :label="t('safety_funds.release_to')"
      v-bind="errorProps('release_to_account_id')"
    />
  </form-dialog>
</template>
