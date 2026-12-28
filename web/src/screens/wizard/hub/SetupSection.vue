<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Setup: a rule with the section's name, then four done-cards. The header is a
 * button, so Tab reaches it and Enter opens or closes the section (KAL-UIX-015).
 */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { useLinkTo } from '../budget-builder/links';
import { SETUP_CARDS } from './setup';

type Setup = components['schemas']['SetupStatus'];

const props = defineProps<{ setup: Setup; open: boolean }>();
defineEmits<{ toggle: [] }>();
const linkTo = useLinkTo();

function done(key: string): boolean {
  return props.setup.steps.some((step) => step.key === key && step.done);
}
</script>

<template>
  <section class="setup">
    <button
      type="button"
      class="k-plain-button k-section-rule setup-head"
      data-section="setup"
      :aria-expanded="open ? 'true' : 'false'"
      @click="$emit('toggle')"
    >
      <span class="k-section-rule-title">{{ t('wizard.setup_title') }}</span>
      <span class="k-muted spa-text-small">
        {{ setup.all_done ? t('wizard.setup_all_done') : t('wizard.setup_subtitle') }}
      </span>
      <span class="spa-grow" />
      <q-icon
        :name="open ? 'keyboard_arrow_up' : 'keyboard_arrow_down'"
        size="20px"
        class="k-ink-2"
      />
    </button>
    <div v-if="open" class="setup-cards">
      <div
        v-for="card in SETUP_CARDS"
        :key="card.key"
        class="k-setup-card setup-card"
        :data-setup-step="card.key"
      >
        <div class="setup-card-head">
          <span :class="done(card.key) ? 'k-setup-tick' : 'k-setup-tick k-setup-tick--todo'">
            <q-icon :name="done(card.key) ? 'check' : card.icon" />
          </span>
          <span class="k-ink spa-text-cell spa-strong setup-card-title">{{ t(card.title) }}</span>
        </div>
        <div class="k-muted spa-text-small k-setup-count setup-card-status">
          {{ done(card.key) ? card.counted(setup) : t(card.hint) }}
        </div>
        <q-btn
          flat
          dense
          no-caps
          class="k-link-action setup-card-go"
          :label="done(card.key) ? t(card.doneAction) : t('wizard.setup_go')"
          v-bind="linkTo(card.path)"
        />
      </div>
    </div>
  </section>
</template>

<style scoped>
.setup-head {
  display: flex;
  align-items: baseline;
  width: 100%;
  cursor: pointer;
  user-select: none;
}
.setup-cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-top: 16px;
}
@media (max-width: 1023.98px) {
  .setup-cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.setup-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.setup-card-head {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}
.setup-card-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.setup-card-status {
  margin-top: 8px;
}
.setup-card-go {
  margin-top: 10px;
  align-self: flex-start;
}
</style>
