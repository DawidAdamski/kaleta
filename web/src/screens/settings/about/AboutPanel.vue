<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → About: what this install is, and, only while the server runs with
 * KALETA_DEBUG, the report an issue needs, its secrets masked by the server.
 */
import { Notify } from 'quasar';
import { onMounted, ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import DebugCard from './DebugCard.vue';

type Instance = components['schemas']['InstanceInfoResponse'];

const instance = shallowRef<Instance | null>(null);
const failed = ref(false);

async function load(): Promise<void> {
  failed.value = false;
  const { data } = await api.GET('/api/v1/instance');
  if (data === undefined) failed.value = true;
  else instance.value = data;
}

onMounted(load);

function copied(): void {
  Notify.create({ type: 'positive', message: t('settings.debug_copied') });
}
</script>

<template>
  <div class="about-panel">
    <section v-if="instance !== null" class="k-surface about-card">
      <div class="spa-row">
        <q-icon name="info" color="primary" size="sm" />
        <h3 class="spa-text-heading k-heading">{{ t('settings.about_title') }}</h3>
      </div>
      <dl class="spa-pairs spa-text-body">
        <dt class="k-muted">{{ t('settings.about_version') }}</dt>
        <dd class="k-mono" data-testid="about-version">{{ instance.version }}</dd>
        <dt class="k-muted">{{ t('settings.about_mode') }}</dt>
        <dd class="k-mono">{{ instance.mode }}</dd>
        <dt class="k-muted">{{ t('settings.about_debug') }}</dt>
        <dd>{{ instance.debug ? t('common.yes') : t('common.no') }}</dd>
      </dl>
      <div class="spa-row">
        <q-btn
          outline
          color="primary"
          icon="code"
          :label="t('settings.about_github')"
          href="https://github.com/DawidAdamski/kaleta"
          target="_blank"
          rel="noopener"
        />
        <q-btn
          outline
          color="primary"
          icon="menu_book"
          :label="t('settings.about_docs')"
          href="/docs"
          target="_blank"
          rel="noopener"
        />
      </div>
    </section>
    <load-failed v-else-if="failed" @retry="load" />
    <debug-card v-if="instance?.debug" @copied="copied" />
  </div>
</template>

<style scoped>
.about-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.about-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
</style>
