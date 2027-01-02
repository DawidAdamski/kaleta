<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Household: the members and their keys, the member's own name and
 * leaving, and the owner's invitations. The member limit and whether data is
 * encrypted come from the session; what may be done to whom, from
 * `GET /household`. Last, the owner's Danger zone: deleting the account.
 */
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import DangerZoneCard from './DangerZoneCard.vue';
import InviteCard from './InviteCard.vue';
import MeCard from './MeCard.vue';
import MembersCard from './MembersCard.vue';

const { value: household, failed, reload } = useAnswer(() => api.GET('/api/v1/household'));
</script>

<template>
  <div class="household-panel" data-testid="household-panel">
    <template v-if="household !== null">
      <members-card :household="household" @changed="reload" />
      <me-card :household="household" @changed="reload" />
      <invite-card v-if="household.is_owner" :household="household" @changed="reload" />
    </template>
    <load-failed v-else-if="failed" @retry="reload" />
    <danger-zone-card :household="household" />
  </div>
</template>

<style scoped>
.household-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>
