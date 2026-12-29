<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * "Needs attention": what every wizard section needs, most urgent first. A wide
 * window gets artboard `1c`'s accent banner, a phone `1f`'s paper card of 44px rows.
 * Severity rides on a glyph in the banner and on the order in the card; both carry
 * `data-severity`. Every row is a control: Enter and Space open it as a click does.
 * The banner's items are `spa-text-body`, 14px/500, where `1c` draws 15px: the type
 * scale steps from 14 to 16 and has no 15.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import type { components } from '../../../generated/api';
import { t, translated } from '../../../i18n';
import { useOpenPage } from '../../../shell/navigation';
import { useNarrow } from '../narrow';
import ActivityCard from './ActivityCard.vue';

type Item = components['schemas']['DashboardActionItem'];
type Severity = components['schemas']['ActionSeverity'];

defineProps<{ cols: number; rows: number }>();

/** Where the rest of the list lives. */
const WIZARD = '/wizard#attention';
const ICON: Readonly<Record<Severity, string>> = {
  danger: 'error',
  warning: 'warning',
  info: 'info',
};

const answer = useAnswer(() => api.GET('/api/v1/dashboard/action-items'));
const found = answer.value;
const failed = computed(() => answer.failed.value && found.value === null);
const narrow = useNarrow();
const openPage = useOpenPage();

function line(item: Item): string {
  return translated(item.title_key, item.params) ?? item.title_key;
}

function open(path: string): void {
  void openPage(path);
}
</script>

<template>
  <activity-card
    v-if="failed || found === null || found.total === 0"
    :title="t('dashboard_widgets.wizard_actions')"
    :loading="found === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <div class="k-muted spa-text-body wizard-actions-empty">
      {{ t('dashboard_widgets.wizard_actions_empty') }}
    </div>
  </activity-card>

  <q-card v-else-if="narrow" flat class="k-surface k-dash-card attention-card">
    <div class="attention-head">
      <span class="k-eyebrow">{{ t('dashboard_widgets.wizard_actions') }}</span>
      <span class="k-mono k-attention-count">{{ found.total }}</span>
    </div>
    <div
      v-for="(item, index) in found.items"
      :key="index"
      class="k-attention-row"
      role="button"
      tabindex="0"
      :data-action-kind="item.kind"
      :data-severity="item.severity"
      @click="open(item.href)"
      @keydown.enter="open(item.href)"
      @keydown.space.prevent="open(item.href)"
    >
      <span class="k-attention-dot" />
      <span class="k-attention-text">{{ line(item) }}</span>
      <q-icon name="chevron_right" size="16px" class="k-muted-strong attention-chevron" />
    </div>
    <div
      v-if="found.more"
      class="k-attention-row"
      role="button"
      tabindex="0"
      @click="open(WIZARD)"
      @keydown.enter="open(WIZARD)"
      @keydown.space.prevent="open(WIZARD)"
    >
      <span class="k-attention-dot" />
      <span class="k-attention-text">
        {{ t('dashboard_widgets.wizard_actions_more', { count: found.more }) }}
      </span>
      <q-icon name="chevron_right" size="16px" class="k-muted-strong attention-chevron" />
    </div>
  </q-card>

  <div v-else class="k-accent-surface k-banner banner">
    <q-icon name="auto_awesome" size="22px" class="k-on-accent" />
    <div class="banner-text">
      <div class="k-eyebrow k-on-accent">{{ t('dashboard_widgets.wizard_actions') }}</div>
      <div class="banner-list wizard-actions-list">
        <!-- Each item keeps the dot after it, so a wrapped line never opens on one. -->
        <span v-for="(item, index) in found.items" :key="index" class="banner-entry">
          <span
            class="k-banner-item banner-item"
            role="button"
            tabindex="0"
            :data-action-kind="item.kind"
            :data-severity="item.severity"
            @click="open(item.href)"
            @keydown.enter="open(item.href)"
            @keydown.space.prevent="open(item.href)"
          >
            <q-icon :name="ICON[item.severity]" size="1rem" class="k-on-accent banner-icon" />
            <span class="spa-text-body spa-strong">{{ line(item) }}</span>
          </span>
          <span v-if="index < found.items.length - 1" class="banner-dot spa-text-body">·</span>
        </span>
        <span v-if="found.more" class="spa-text-body k-on-accent">
          {{ t('dashboard_widgets.wizard_actions_more', { count: found.more }) }}
        </span>
      </div>
    </div>
    <q-btn
      unelevated
      no-caps
      dense
      class="k-banner-btn banner-btn"
      :label="t('dashboard_widgets.wizard_actions_open')"
      @click="open(WIZARD)"
    />
  </div>
</template>

<style scoped>
.attention-card {
  width: 100%;
  height: 100%;
}
.attention-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.attention-chevron {
  flex: none;
}
.banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 18px;
  width: 100%;
  height: 100%;
  padding: 18px 24px;
  border-radius: 14px;
}
/* A floor, not `min-width: 0`: a flex item shrinks before its row wraps, and the
   message would fold to one word a line beside a button that keeps its width. */
.banner-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 180px;
}
.banner-list {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}
.banner-entry {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
}
.banner-dot {
  opacity: 0.6;
}
.banner-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.banner-icon {
  flex: none;
}
.banner-btn {
  flex: none;
}
</style>
