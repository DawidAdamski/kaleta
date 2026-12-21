<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import type { components } from '../generated/api';
import { t } from '../i18n';

defineProps<{ item: components['schemas']['NotificationResponse'] }>();
defineEmits<{ open: []; read: []; dismiss: [] }>();
</script>

<template>
  <q-card
    flat
    bordered
    class="spa-note"
    :class="{ 'k-accent-rule': item.read_at === null }"
    :data-testid="`notification-${item.id}`"
  >
    <div :class="{ 'spa-strong': item.read_at === null }">{{ item.title }}</div>
    <div class="k-muted">{{ item.body }}</div>
    <div class="spa-row">
      <q-btn
        flat
        dense
        no-caps
        size="sm"
        :label="t('notifications.open')"
        :data-testid="`notification-open-${item.id}`"
        @click="$emit('open')"
      />
      <q-btn
        v-if="item.read_at === null"
        flat
        dense
        no-caps
        size="sm"
        :label="t('notifications.mark_read')"
        :data-testid="`notification-read-${item.id}`"
        @click="$emit('read')"
      />
      <q-btn
        flat
        dense
        no-caps
        size="sm"
        :label="t('notifications.dismiss')"
        :data-testid="`notification-dismiss-${item.id}`"
        @click="$emit('dismiss')"
      />
    </div>
  </q-card>
</template>
