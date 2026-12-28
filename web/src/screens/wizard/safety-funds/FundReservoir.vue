<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A fund drawn as water standing in a basin (KAL-RSV). How full it is, its state and
 * its width come from the API (`reservoir` of a fund's card); this only draws them.
 * Every number stays text: the picture has a name and a `<title>`, and the percentage
 * is SVG text. The wave holds still while the tab is hidden (`k-tab-hidden`).
 */
import { computed, onBeforeUnmount, onMounted, useId } from 'vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

type Level = components['schemas']['ReservoirLevelResponse'];

const props = defineProps<{
  name: string;
  current: string;
  target: string;
  currency: string;
  level: Level;
}>();

const HEIGHT = 132;
const MAX_WIDTH = 520;
const RIM_TOP = 18;
const PAD = 4;
const WAVE = 4;

const clipId = `k-res-clip-${useId()}`;
const unavailable = computed(() => props.level.state === 'unavailable');
const width = computed(() => Math.round(MAX_WIDTH * Number(props.level.width)));
const span = computed(() => width.value - 2 * PAD);
const innerHeight = HEIGHT - PAD - RIM_TOP;
const fill = computed(() => Number(props.level.fill));
const waterY = computed(() => RIM_TOP + innerHeight * (1 - fill.value));

const label = computed(() =>
  unavailable.value
    ? t('safety_funds.reservoir_aria_unavailable', { name: props.name })
    : t('safety_funds.reservoir_aria', {
        name: props.name,
        current: figuresText(props.current),
        target: figuresText(props.target),
        currency: props.currency,
        percent: props.level.percent,
      }),
);
const caption = computed(() => {
  if (unavailable.value) return '—';
  if (props.level.state === 'overflow') {
    return t('safety_funds.reservoir_overflow', { percent: props.level.percent });
  }
  return `${props.level.percent}%`;
});

/** A band two periods wide, filled down to its base; the CSS slides it by one. */
const wave = computed(() => {
  const half = span.value / 2;
  let path = `M0 ${WAVE}`;
  for (let i = 0; i < 4; i += 1) {
    const dy = i % 2 === 0 ? -WAVE : WAVE;
    path += ` q${(half / 2).toFixed(2)} ${dy * 2} ${half.toFixed(2)} 0`;
  }
  return `${path} V${WAVE * 4} H0 Z`;
});
const spill = computed(() => {
  const left = PAD + 6;
  const right = width.value - PAD - 6;
  const lip = RIM_TOP + 2;
  return `M${left} ${lip} q-4 -10 6 -14 M${right} ${lip} q4 -10 -6 -14`;
});

function onVisibility(): void {
  document.documentElement.classList.toggle('k-tab-hidden', document.hidden);
}
onMounted(() => document.addEventListener('visibilitychange', onVisibility));
onBeforeUnmount(() => document.removeEventListener('visibilitychange', onVisibility));
</script>

<template>
  <div class="k-reservoir-host reservoir">
    <svg
      :class="['k-reservoir', `k-reservoir--${level.state}`]"
      role="img"
      :width="width"
      :height="HEIGHT"
      :viewBox="`0 0 ${width} ${HEIGHT}`"
      :data-state="level.state"
      :data-percent="level.percent"
      :data-fill="level.fill"
      :aria-label="label"
      xmlns="http://www.w3.org/2000/svg"
    >
      <title>{{ label }}</title>
      <defs>
        <clipPath :id="clipId">
          <rect :x="PAD" :y="RIM_TOP" :width="span" :height="innerHeight" rx="10" />
        </clipPath>
      </defs>
      <rect
        class="k-reservoir__basin"
        :x="PAD"
        :y="RIM_TOP"
        :width="span"
        :height="innerHeight"
        rx="10"
      />
      <g v-if="fill > 0" :clip-path="`url(#${clipId})`">
        <rect
          class="k-reservoir__water"
          :x="PAD"
          :y="waterY.toFixed(2)"
          :width="span"
          :height="(HEIGHT - PAD - waterY).toFixed(2)"
        />
        <g :transform="`translate(${PAD} ${(waterY - WAVE).toFixed(2)})`">
          <path class="k-reservoir__wave" :d="wave" />
        </g>
      </g>
      <rect
        class="k-reservoir__rim"
        :x="PAD"
        :y="RIM_TOP"
        :width="span"
        :height="innerHeight"
        rx="10"
      />
      <path v-if="level.state === 'overflow'" class="k-reservoir__spill" :d="spill" />
      <text
        class="k-reservoir__label"
        :x="(width / 2).toFixed(1)"
        :y="(RIM_TOP + innerHeight / 2 + 6).toFixed(1)"
        text-anchor="middle"
      >
        {{ caption }}
      </text>
    </svg>
    <div v-if="unavailable" class="k-reservoir__note spa-text-small">
      {{ t('safety_funds.reservoir_unavailable') }}
    </div>
  </div>
</template>

<style scoped>
.reservoir {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 28px;
}
</style>
