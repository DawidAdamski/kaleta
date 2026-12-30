<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 1: which bank the statements come from. Coverage and history are not steps;
 * they wait open under the formats, for the step with nothing else to do.
 */
import type { components } from '../../generated/api';
import { t, translated } from '../../i18n';
import CoveragePanel from './CoveragePanel.vue';

type ProfileItem = components['schemas']['ImportProfileResponse'];
type Profile = components['schemas']['ImportProfile'];

defineProps<{
  profiles: readonly ProfileItem[];
  chosen: Profile;
  accounts: readonly components['schemas']['AccountActivityResponse'][] | null;
  runs: readonly components['schemas']['ImportRunResponse'][] | null;
}>();
defineEmits<{ choose: [profile: Profile] }>();
</script>

<template>
  <q-card flat class="k-surface import-card">
    <div class="k-muted k-eyebrow import-format__label">{{ t('import.profile_label') }}</div>
    <div class="import-format__chips">
      <q-btn
        v-for="profile in profiles"
        :key="profile.key"
        flat
        no-caps
        dense
        class="k-format-chip spa-text-cell"
        :class="{ 'k-format-chip--on': profile.key === chosen }"
        :icon="profile.icon"
        :label="translated(profile.label_key) ?? profile.key"
        :disable="!profile.enabled"
        @click="$emit('choose', profile.key)"
      >
        <q-tooltip v-if="!profile.enabled">{{ t('import.profile_coming_soon') }}</q-tooltip>
      </q-btn>
    </div>
    <div class="import-format__help spa-text-body k-muted">
      <div>{{ t('import.profile_generic_help') }}</div>
      <div>{{ t('import.profile_mbank_help') }}</div>
      <div>{{ t('import.profile_wise_help') }}</div>
    </div>
  </q-card>
  <q-expansion-item
    default-opened
    class="k-disclosure spa-text-body"
    :label="t('import.reference_panels')"
  >
    <coverage-panel :accounts="accounts" :runs="runs" />
  </q-expansion-item>
  <slot />
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-format__label {
  margin-bottom: 12px;
}
.import-format__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.import-format__help {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 12px;
}
</style>
