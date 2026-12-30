<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Six nodes on a line (artboard `2d`): ticked behind the work, the accent on the
 * step the work is on, outlines ahead. The step on screen is ringed when the reader
 * walked back behind the work. A node is a link while the reader may stand on it.
 */
import { t } from '../../i18n';
import { ALL_STEPS, STEP_LABEL_KEYS } from './wizard';

const props = defineProps<{
  /** Where the work is. */
  current: number;
  /** The step on screen. */
  viewed: number;
  /** The steps the reader may stand on. */
  walkable: readonly number[];
}>();
const emit = defineEmits<{ step: [step: number] }>();

function walk(step: number): void {
  if (props.walkable.includes(step)) emit('step', step);
}
</script>

<template>
  <div class="import-steps">
    <template v-for="step in ALL_STEPS" :key="step">
      <span
        v-if="step !== ALL_STEPS[0]"
        class="import-steps__rule"
        :class="{ 'import-steps__rule--done': step < current || step === viewed }"
      />
      <div
        class="import-steps__step"
        :class="{ 'cursor-pointer': walkable.includes(step) }"
        :data-step="step"
        :aria-current="step === current ? 'step' : undefined"
        :role="walkable.includes(step) ? 'button' : undefined"
        :tabindex="walkable.includes(step) ? 0 : undefined"
        @click="walk(step)"
        @keydown.enter="walk(step)"
        @keydown.space.prevent="walk(step)"
      >
        <span
          class="k-step"
          :class="{
            'k-step--done': step < current,
            'k-step--now': step === current,
            'k-step--reading': step === viewed && step !== current,
            'k-step--waiting': step === current && step !== viewed,
          }"
          :aria-label="t(STEP_LABEL_KEYS[step] ?? 'import.step_format')"
        >
          <q-icon v-if="step < current && step !== viewed" name="check" size="14px" />
          <span v-else class="k-mono">{{ step }}</span>
        </span>
        <span
          class="k-step-label"
          :class="{
            'k-step-label--now': step === viewed,
            'import-steps__label--done': step < current,
          }"
          >{{ t(STEP_LABEL_KEYS[step] ?? 'import.step_format') }}</span
        >
      </div>
    </template>
  </div>
</template>

<style scoped>
.import-steps {
  display: flex;
  align-items: center;
}
.import-steps__step {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 7px;
  outline-offset: 4px;
}
.import-steps__rule {
  flex: 1;
  height: 1.5px;
  margin: 0 8px 18px;
  background: var(--k-rule);
}
.import-steps__rule--done {
  background: var(--k-ink);
}
/* An outlined node is 22px inside its border, as drawn; a filled one has none. */
.k-step {
  box-sizing: content-box;
  border: 1.5px solid var(--k-border-strong);
  background: transparent;
  color: var(--k-muted);
}
.k-step.k-step--done {
  border-width: 0;
  border-color: var(--k-ink);
  background: var(--k-ink);
  color: var(--k-ground);
}
/* The step on screen is the filled accent disc with its number, as the artboard
   draws it. The step the work waits on, when the reader stands behind it, is
   drawn as a step ahead: the reader is where the accent is. */
.k-step.k-step--now {
  border-color: var(--k-border-strong);
  background: transparent;
  color: var(--k-muted);
}
.k-step.k-step--reading,
.k-step.k-step--now:not(.k-step--waiting) {
  border-width: 0;
  border-color: var(--k-accent);
  background: var(--k-accent);
  color: var(--k-on-accent);
  box-shadow: none;
}
.k-step-label {
  text-align: left;
  white-space: nowrap;
}
.import-steps__label--done {
  color: var(--k-ink-2);
}
</style>
