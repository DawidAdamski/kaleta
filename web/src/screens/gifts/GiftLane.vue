<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The name of a person (a row) or an occasion (a column), with its menu: rename,
 * move, remove. A removed one stays, muted, in the years that hold its gifts.
 */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Lane = components['schemas']['GiftLaneResponse'];

const props = defineProps<{ lane: Lane; column: boolean; first: boolean; last: boolean }>();
const emit = defineEmits<{ rename: []; move: [step: -1 | 1]; remove: [] }>();

const back = computed(() => t(props.column ? 'gifts.move_left' : 'gifts.move_up'));
const forward = computed(() => t(props.column ? 'gifts.move_right' : 'gifts.move_down'));
</script>

<template>
  <div class="gift-lane" :class="{ 'gift-lane--column': column }">
    <span
      class="gift-lane-name spa-strong"
      :class="{ 'k-muted gift-lane-archived': lane.archived }"
    >
      {{ lane.name }}
    </span>
    <icon-button
      icon="more_vert"
      :name="t('gifts.lane_options', { name: lane.name })"
      :tooltip="false"
      size="xs"
      class="k-muted"
    >
      <q-menu>
        <q-list dense>
          <q-item v-close-popup clickable @click="emit('rename')">
            <q-item-section>{{ t('gifts.rename') }}</q-item-section>
          </q-item>
          <q-item v-if="!first" v-close-popup clickable @click="emit('move', -1)">
            <q-item-section>{{ back }}</q-item-section>
          </q-item>
          <q-item v-if="!last" v-close-popup clickable @click="emit('move', 1)">
            <q-item-section>{{ forward }}</q-item-section>
          </q-item>
          <q-item v-close-popup clickable @click="emit('remove')">
            <q-item-section>{{ t('gifts.archive') }}</q-item-section>
          </q-item>
        </q-list>
      </q-menu>
    </icon-button>
  </div>
</template>

<style scoped>
.gift-lane {
  display: flex;
  align-items: center;
  flex-wrap: nowrap;
}
.gift-lane--column {
  justify-content: flex-end;
}
.gift-lane-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 240px;
}
.gift-lane-archived {
  font-style: italic;
}
</style>
