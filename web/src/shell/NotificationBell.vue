<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { api } from '../api/client';
import type { components } from '../generated/api';
import { t } from '../i18n';
import { useSessionStore } from '../stores/session';
import IconButton from '../components/IconButton.vue';
import NotificationCard from './NotificationCard.vue';
import { useOpenPage } from './navigation';

type Notification = components['schemas']['NotificationResponse'];

const openPage = useOpenPage();
const session = useSessionStore();
const items = ref<Notification[]>([]);
const open = ref(false);
const unread = computed(() => items.value.filter((item) => item.read_at === null));
const days = computed(() => [...Map.groupBy(items.value, (item) => item.target_date)]);

async function refresh(): Promise<void> {
  const { data } = await api.GET('/api/v1/notifications/', {
    params: { query: { lang: session.current().language } },
  });
  if (data !== undefined) items.value = data;
}

function call(action: 'read' | 'dismiss', id: number) {
  const params = { path: { notification_id: id } };
  return action === 'read'
    ? api.POST('/api/v1/notifications/{notification_id}/read', { params })
    : api.POST('/api/v1/notifications/{notification_id}/dismiss', { params });
}

async function act(action: 'read' | 'dismiss', id: number): Promise<void> {
  await call(action, id);
  await refresh();
}

/** One request each: the list is exactly what "all" means, and there is no route for it. */
async function readAll(): Promise<void> {
  await Promise.all(unread.value.map((item) => call('read', item.id)));
  await refresh();
}

async function visit(item: Notification): Promise<void> {
  // A page of the SPA keeps this bell: it must not go on counting what was read.
  if (item.read_at === null) {
    await call('read', item.id);
    await refresh();
  }
  open.value = false;
  await openPage(item.link);
}

async function show(): Promise<void> {
  await refresh();
  open.value = true;
}

onMounted(refresh);
</script>

<template>
  <icon-button
    icon="notifications"
    :name="t('notifications.bell')"
    class="k-header-icon"
    data-testid="notification-bell"
    @click="show"
  >
    <q-badge
      v-if="unread.length > 0"
      floating
      rounded
      color="negative"
      data-testid="notification-badge"
      >{{ unread.length }}</q-badge
    >
  </icon-button>
  <q-dialog v-model="open" position="right" full-height>
    <q-card class="spa-side-card" data-testid="notification-list">
      <div class="spa-row">
        <h2 class="spa-dialog-title spa-grow">{{ t('notifications.drawer_title') }}</h2>
        <icon-button
          icon="done_all"
          :name="t('notifications.mark_all_read')"
          data-testid="notification-mark-all"
          @click="readAll"
        />
        <q-btn v-close-popup flat round dense icon="close" :aria-label="t('common.close')" />
      </div>
      <p v-if="items.length === 0" class="k-muted" data-testid="notification-empty">
        {{ t('notifications.empty') }}
      </p>
      <template v-for="[day, group] in days" :key="day">
        <div class="k-eyebrow">{{ day }}</div>
        <notification-card
          v-for="item in group"
          :key="item.id"
          :item="item"
          @open="visit(item)"
          @read="act('read', item.id)"
          @dismiss="act('dismiss', item.id)"
        />
      </template>
    </q-card>
  </q-dialog>
</template>
