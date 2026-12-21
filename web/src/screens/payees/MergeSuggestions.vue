<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The card over the table with the payees that look like one merchant. */
import PayeeMergeSuggestion from '../../components/PayeeMergeSuggestion.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Group = components['schemas']['PayeeGroupResponse'];
defineProps<{ groups: readonly Group[] }>();
defineEmits<{ changed: [] }>();

/** A group that lost or gained a member is another question, with fields of its own. */
function keyOf(group: Group): string {
  return group.items.map(({ id }) => id).join('-');
}
</script>

<template>
  <section class="k-surface merge-suggestions">
    <div class="merge-suggestions-head">
      <h3 class="merge-suggestions-title k-heading">{{ t('payees.suggestions_heading') }}</h3>
      <q-badge rounded color="warning">
        {{ t('housekeeping.group_count', { count: groups.length }) }}
      </q-badge>
    </div>
    <div class="merge-suggestions-hint k-muted">{{ t('payees.suggestions_hint') }}</div>
    <payee-merge-suggestion
      v-for="group in groups"
      :key="keyOf(group)"
      :group="group"
      @changed="$emit('changed')"
    />
  </section>
</template>

<style scoped>
.merge-suggestions {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.merge-suggestions-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.merge-suggestions-title {
  margin: 0;
  font-size: 18px;
  font-weight: 500;
  line-height: 28px;
  letter-spacing: normal;
}
.merge-suggestions-hint {
  font-size: 14px;
  line-height: 20px;
}
</style>
