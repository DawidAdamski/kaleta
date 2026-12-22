<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import IconButton from '../../components/IconButton.vue';
import InstitutionAvatar from '../../components/InstitutionAvatar.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

defineProps<{ institution: components['schemas']['InstitutionResponse'] }>();
defineEmits<{ edit: []; delete: [] }>();
</script>

<template>
  <q-card class="institution-card">
    <div class="institution-head">
      <institution-avatar :institution="institution" />
      <div class="institution-title">
        <div class="spa-text-subheading">{{ institution.name }}</div>
        <div class="spa-text-small k-muted">{{ t(`institutions.${institution.type}`) }}</div>
      </div>
    </div>
    <div v-if="institution.description" class="institution-description spa-text-body k-muted">
      {{ institution.description }}
    </div>
    <!-- Text, not a link: it may be any text, also `javascript:`. -->
    <div v-if="institution.website" class="institution-website spa-text-small text-primary">
      {{ institution.website }}
    </div>
    <div class="institution-actions">
      <icon-button
        icon="edit"
        :name="t('common.edit')"
        :tooltip="false"
        size="sm"
        color="primary"
        @click="$emit('edit')"
      />
      <icon-button
        icon="delete"
        :name="t('common.delete')"
        :tooltip="false"
        size="sm"
        color="negative"
        @click="$emit('delete')"
      />
    </div>
  </q-card>
</template>

<style scoped>
.institution-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
}
.institution-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.institution-title {
  min-width: 0;
  overflow-wrap: anywhere;
}
.institution-description {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.institution-website {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.institution-actions {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 4px;
}
</style>
