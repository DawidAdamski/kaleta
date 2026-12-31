<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Example data: one button per feature and one for all, safe to press twice, and
 * below them the one destructive reset. Before adding, the question names the
 * features that already hold rows and will be left alone.
 */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import { t, type MessageKey } from '../../../i18n';
import DataCard from './DataCard.vue';

const emit = defineEmits<{ seeded: [] }>();

const { value: status, reload } = useAnswer(() => api.GET('/api/v1/data/seed'));
const features = computed(() => status.value?.features ?? []);
const asking = ref(false);
const pending = ref<{ keys: string[]; label: string }>({ keys: [], label: '' });
const resetting = ref(false);
const busy = ref(false);

function label(labelKey: string): string {
  return t(labelKey as MessageKey);
}

const question = computed(() => {
  const filled = features.value.filter(
    (feature) => pending.value.keys.includes(feature.key) && feature.rows > 0,
  );
  if (filled.length === 0) {
    return t('settings.example_data_confirm_body', { feature: pending.value.label });
  }
  const names = filled.map((feature) => `${label(feature.label_key)} (${feature.rows})`);
  return t('settings.example_data_confirm_skip', { names: names.join(', ') });
});

function ask(keys: string[], name: string): void {
  pending.value = { keys, label: name };
  asking.value = true;
}

async function seed(): Promise<void> {
  busy.value = true;
  try {
    const { data } = await api.POST('/api/v1/data/seed', { body: { keys: pending.value.keys } });
    if (data === undefined) return;
    if (data.written > 0) {
      Notify.create({
        type: 'positive',
        message: t('settings.example_data_done', { rows: data.written }),
      });
    } else {
      Notify.create({ type: 'info', message: t('settings.example_data_nothing_to_do') });
    }
    await reload();
    emit('seeded');
  } finally {
    busy.value = false;
  }
}

async function reset(): Promise<void> {
  busy.value = true;
  try {
    const { data } = await api.POST('/api/v1/data/seed/reset');
    if (data === undefined) return;
    Notify.create({
      type: 'positive',
      message: t('settings.seed_done', { tx: data.transactions, months: t('settings.seed_years') }),
    });
    await reload();
    emit('seeded');
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <data-card
    icon="dataset"
    :title="t('settings.example_data_title')"
    :hint="t('settings.example_data_hint')"
  >
    <div class="data-actions">
      <q-btn
        unelevated
        color="primary"
        icon="auto_awesome"
        :label="t('settings.example_data_all')"
        :loading="busy"
        @click="
          ask(
            features.map((feature) => feature.key),
            t('settings.example_data_all'),
          )
        "
      />
    </div>
    <ul class="seed-list">
      <li v-for="feature in features" :key="feature.key" class="seed-row">
        <q-btn
          outline
          dense
          no-caps
          align="left"
          color="primary"
          class="seed-button"
          :icon="feature.icon"
          :label="label(feature.label_key)"
          :disable="busy"
          @click="ask([feature.key], label(feature.label_key))"
        />
        <span class="spa-text-small k-muted">
          {{
            feature.rows > 0
              ? t('settings.example_data_rows', { count: feature.rows })
              : t('settings.example_data_empty')
          }}
        </span>
      </li>
    </ul>
    <q-separator />
    <div class="data-actions">
      <q-btn
        outline
        color="negative"
        icon="restart_alt"
        :label="t('settings.seed_btn')"
        :disable="busy"
        @click="resetting = true"
      >
        <q-tooltip>{{ t('settings.seed_confirm_body') }}</q-tooltip>
      </q-btn>
    </div>

    <confirm-dialog
      v-model="asking"
      :title="t('settings.example_data_confirm_title')"
      :question="question"
      :action="{ label: t('settings.example_data_confirm_btn'), icon: 'dataset' }"
      @confirm="seed"
    />
    <confirm-dialog
      v-model="resetting"
      :title="t('settings.seed_confirm_title')"
      :question="t('settings.seed_confirm_body')"
      :action="{ label: t('settings.seed_btn'), icon: 'restart_alt' }"
      @confirm="reset"
    />
  </data-card>
</template>

<style scoped>
.seed-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.seed-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.seed-button {
  width: 224px;
}
</style>
