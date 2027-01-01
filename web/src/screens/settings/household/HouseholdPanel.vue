<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Household: the members and their keys, invitations, and the family's
 * Danger zone. The member limit is `household_max_members` of the session; an
 * action that needs a fresh code uses `../StepUpDialog.vue`.
 */
</script>

<template>
  <div class="household-panel" data-testid="household-panel"></div>
</template>

<style scoped>
.household-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>
