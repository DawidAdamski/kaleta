<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One subscription: what it is, when it charges next, its note, and what may be done to it. */
import { computed, ref } from 'vue';
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { cadenceText, dayText } from './subscriptionText';

const props = defineProps<{
  sub: components['schemas']['SubscriptionPanelItem'];
  focused: boolean;
}>();
defineEmits<{
  edit: [];
  mute: [];
  cancel: [];
  reactivate: [];
  delete: [];
}>();

const STATUS_COLOR = { active: 'positive', muted: 'amber-7', cancelled: 'grey-6' } as const;
const color = computed(() => STATUS_COLOR[props.sub.status]);
const noteOpen = ref(false);

const subtitle = computed(() => {
  const sub = props.sub;
  const parts = [cadenceText(sub.cadence_kind, sub.cadence_days)];
  if (sub.status === 'muted' && sub.muted_until) {
    parts.push(t('subscriptions.muted_until', { date: dayText(sub.muted_until) }));
  } else if (sub.status === 'cancelled' && sub.cancelled_at) {
    parts.push(t('subscriptions.cancelled_on', { date: dayText(sub.cancelled_at) }));
  } else if (sub.cancelled_at) {
    parts.push(t('subscriptions.cancels_on', { date: dayText(sub.cancelled_at) }));
  } else if (sub.next_expected_at) {
    parts.push(dayText(sub.next_expected_at));
  }
  return parts.join(' · ');
});
</script>

<template>
  <div
    :id="`subscription-${sub.id}`"
    class="subs-row"
    :class="{
      'subs-row--quiet': sub.status !== 'active',
      'subs-row--focused k-accent-soft': focused,
    }"
    :aria-current="focused ? 'true' : undefined"
  >
    <q-icon name="subscriptions" size="1.3rem" :color="color" />
    <div class="subs-main">
      <div class="spa-text-body spa-strong subs-name">{{ sub.name }}</div>
      <div class="spa-text-small k-muted">{{ subtitle }}</div>
      <template v-if="sub.notes_preview">
        <button
          v-if="sub.notes_fold"
          type="button"
          class="k-plain-button subs-note"
          :aria-expanded="noteOpen ? 'true' : 'false'"
          @click="noteOpen = !noteOpen"
        >
          <q-icon name="sticky_note_2" size="0.9rem" class="k-muted" />
          <span class="spa-text-small k-muted" :class="{ 'subs-note-full': noteOpen }">
            {{ noteOpen ? sub.notes : sub.notes_preview }}
          </span>
        </button>
        <div v-else class="subs-note">
          <q-icon name="sticky_note_2" size="0.9rem" class="k-muted" />
          <span class="spa-text-small k-muted">{{ sub.notes_preview }}</span>
        </div>
      </template>
    </div>
    <q-chip dense outline :color="color" class="spa-text-small">
      {{ t(`subscriptions.status_${sub.status}`) }}
    </q-chip>
    <span class="k-amount k-amount--out k-mono spa-text-body subs-amount">
      {{ figuresText(sub.amount) }}
    </span>
    <div class="subs-actions">
      <icon-button
        icon="edit"
        color="grey-7"
        :name="t('subscriptions.action_edit')"
        @click="$emit('edit')"
      />
      <icon-button
        v-if="sub.can_mute"
        icon="volume_off"
        color="grey-7"
        :name="t('subscriptions.action_mute')"
        @click="$emit('mute')"
      />
      <icon-button
        v-if="sub.can_cancel"
        icon="cancel"
        color="amber-7"
        :name="t('subscriptions.action_cancel')"
        @click="$emit('cancel')"
      />
      <icon-button
        v-if="sub.can_reactivate"
        icon="refresh"
        color="primary"
        :name="t('subscriptions.action_reactivate')"
        @click="$emit('reactivate')"
      />
      <icon-button
        icon="delete"
        color="negative"
        :name="t('subscriptions.action_delete')"
        @click="$emit('delete')"
      />
    </div>
  </div>
</template>

<style scoped>
.subs-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 8px;
  border-radius: 8px;
}
.subs-row--quiet {
  opacity: 0.75;
}
.subs-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 160px;
}
.subs-name {
  overflow-wrap: anywhere;
}
.subs-note {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 2px;
  text-align: left;
  cursor: pointer;
}
div.subs-note {
  cursor: default;
}
.subs-note[aria-expanded='true'] {
  align-items: flex-start;
}
.subs-note-full {
  white-space: pre-line;
}
.subs-amount {
  width: 96px;
  text-align: right;
}
.subs-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>
