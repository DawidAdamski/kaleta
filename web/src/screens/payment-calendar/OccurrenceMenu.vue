<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Settle a due occurrence other than by posting it: link it to a payment, or skip it. */
import IconButton from '../../components/IconButton.vue';
import { t } from '../../i18n';

defineEmits<{ link: []; skip: [] }>();
</script>

<template>
  <icon-button
    icon="more_horiz"
    size="sm"
    class="k-muted"
    :name="t('payment_calendar.occurrence_actions')"
    :tooltip="false"
  >
    <q-menu>
      <q-list>
        <q-item v-close-popup clickable @click="$emit('link')">
          <q-item-section>{{ t('payment_calendar.link_existing') }}</q-item-section>
        </q-item>
        <q-item v-close-popup clickable @click="$emit('skip')">
          <q-item-section>{{ t('payment_calendar.skip') }}</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </icon-button>
</template>
