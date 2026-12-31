<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings, Notifications: the family's reminder schedule and the member's own
 * channels. Two forms, each saved on its own, so a refused webhook leaves the
 * schedule as it was.
 */
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import FamilySchedule from './FamilySchedule.vue';
import MemberChannels from './MemberChannels.vue';

const schedule = useAnswer(() => api.GET('/api/v1/notifications/settings'));
const channels = useAnswer(() => api.GET('/api/v1/notifications/preferences'));

function retry(): void {
  void schedule.reload();
  void channels.reload();
}
</script>

<template>
  <load-failed v-if="schedule.failed.value || channels.failed.value" @retry="retry" />
  <div
    v-else-if="schedule.value.value !== null && channels.value.value !== null"
    class="notifications-panel"
  >
    <family-schedule :saved="schedule.value.value" />
    <member-channels :saved="channels.value.value" />
  </div>
</template>

<style scoped>
.notifications-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 720px;
}
</style>
