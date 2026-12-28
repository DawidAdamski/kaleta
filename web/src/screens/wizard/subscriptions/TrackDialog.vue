<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Tracks a detected charge, filed under the purpose the API suggests, or one the member picks. */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Schemas = components['schemas'];
const props = defineProps<{
  candidate: Schemas['SubscriptionCandidateResponse'] | null;
  categories: readonly Schemas['SubscriptionCategoryOption'][];
  windowDays: number;
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const { clear, errorProps } = useFieldErrors(['category_id'] as const, open);

const category = ref<number | null>(null);
const options = computed(() =>
  props.categories.map((option) => ({ value: option.id, label: option.label })),
);

function reset(): void {
  clear();
  category.value = props.candidate?.suggested_category_id ?? null;
}

async function save(): Promise<boolean> {
  const candidate = props.candidate;
  if (candidate === null) return true;
  clear();
  const { response } = await api.POST('/api/v1/subscriptions/candidates/track', {
    body: { key: candidate.key, category_id: category.value, window_days: props.windowDays },
  });
  if (response.status === 422) return false;
  if (response.ok) {
    Notify.create({
      type: 'positive',
      message: t('subscriptions.tracked', { name: candidate.name }),
    });
  }
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('subscriptions.confirm_title')"
    :save="save"
    :width="480"
    :action="{ label: t('subscriptions.detector_confirm'), icon: 'check' }"
    @reset="reset"
  >
    <div class="spa-text-body k-muted">
      {{ t('subscriptions.confirm_body', { name: candidate?.name ?? '' }) }}
    </div>
    <q-select
      v-model="category"
      :options="options"
      emit-value
      map-options
      clearable
      :label="t('subscriptions.confirm_sub_category')"
      v-bind="errorProps('category_id')"
    />
    <div class="spa-text-body k-muted">{{ t('subscriptions.confirm_hint') }}</div>
  </form-dialog>
</template>
