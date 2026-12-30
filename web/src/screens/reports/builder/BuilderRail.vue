<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The rail beside the sentence (artboard `3e`): what to group by, what to measure,
 * and the saved reports. A field is picked by a click, Enter or Space, or dragged
 * onto its part of the sentence. A saved report opens by its name; its × deletes it
 * at once, as on the old page, and the focus moves to a neighbour.
 */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import {
  CHARTS,
  DIMENSIONS,
  METRICS,
  dimensionText,
  railMetricText,
  type Dimension,
  type Metric,
} from './builderText';
import { DRAGGING, writeField, type DragGroup } from './dragField';

type Saved = components['schemas']['SavedReportResponse'];

defineProps<{
  dimension: Dimension;
  metric: Metric;
  saved: readonly Saved[] | null;
}>();
const emit = defineEmits<{
  dimension: [dimension: Dimension];
  metric: [metric: Metric];
  open: [report: Saved];
  /** `focus` is where the keyboard goes once the report's row is gone. */
  delete: [report: Saved, focus: string];
}>();

function dragStart(event: DragEvent, group: DragGroup, key: string): void {
  if (event.dataTransfer !== null) writeField(event.dataTransfer, group, key);
  document.body.classList.add(DRAGGING);
}

function dragEnd(): void {
  document.body.classList.remove(DRAGGING);
}

function chartIcon(report: Saved): string {
  return CHARTS.find((chart) => chart.type === report.config.chart_type)?.icon ?? 'bar_chart';
}

/** The next report's name, the one before it, or the first field when none is left. */
function afterDelete(saved: readonly Saved[], index: number): string {
  const next = saved[index + 1] ?? saved[index - 1];
  return next === undefined
    ? `[data-rail-row="dimension:${DIMENSIONS[0]}"]`
    : `[data-saved-report="${next.id}"]`;
}
</script>

<template>
  <aside class="k-report-rail builder-rail">
    <div class="k-rail-eyebrow builder-rail-eyebrow">{{ t('reports.group_by') }}</div>
    <div class="builder-rail-list">
      <!-- A row and not a <button>: it is dragged, and Firefox does not drag a button. -->
      <div
        v-for="key in DIMENSIONS"
        :key="key"
        class="k-rail-row"
        :class="{ 'k-rail-row--on': key === dimension }"
        role="button"
        tabindex="0"
        draggable="true"
        :aria-pressed="key === dimension ? 'true' : 'false'"
        :data-rail-row="`dimension:${key}`"
        @click="emit('dimension', key)"
        @keydown.enter.prevent="emit('dimension', key)"
        @keydown.space.prevent="emit('dimension', key)"
        @dragstart="dragStart($event, 'dimension', key)"
        @dragend="dragEnd"
      >
        <q-icon
          name="drag_indicator"
          size="16px"
          :class="key === dimension ? 'k-accent-text' : 'k-muted'"
        />
        <span>{{ dimensionText(key) }}</span>
      </div>
    </div>

    <div class="k-rail-eyebrow builder-rail-eyebrow builder-rail-group">
      {{ t('reports.measure') }}
    </div>
    <div class="builder-rail-list">
      <div
        v-for="key in METRICS"
        :key="key"
        class="k-rail-row"
        :class="{ 'k-rail-row--on': key === metric }"
        role="button"
        tabindex="0"
        draggable="true"
        :aria-pressed="key === metric ? 'true' : 'false'"
        :data-rail-row="`metric:${key}`"
        @click="emit('metric', key)"
        @keydown.enter.prevent="emit('metric', key)"
        @keydown.space.prevent="emit('metric', key)"
        @dragstart="dragStart($event, 'metric', key)"
        @dragend="dragEnd"
      >
        <q-icon
          name="drag_indicator"
          size="16px"
          :class="key === metric ? 'k-accent-text' : 'k-muted'"
        />
        <span>{{ railMetricText(key) }}</span>
      </div>
    </div>

    <div class="k-rail-eyebrow builder-rail-eyebrow builder-rail-group">
      {{ t('reports.saved') }}
    </div>
    <div class="builder-rail-saved">
      <div v-if="saved !== null && saved.length === 0" class="k-muted spa-text-small">
        {{ t('reports.saved_none') }}
      </div>
      <div v-for="(report, index) in saved ?? []" :key="report.id" class="k-rail-saved">
        <!-- The name is the control, not the row: the row also holds the delete button. -->
        <button
          type="button"
          class="k-plain-button builder-rail-name"
          :data-saved-report="report.id"
          @click="emit('open', report)"
        >
          {{ report.name }}
        </button>
        <q-icon :name="chartIcon(report)" size="15px" class="k-muted" />
        <icon-button
          icon="close"
          :name="t('common.delete')"
          size="10px"
          class="k-muted"
          @click="emit('delete', report, afterDelete(saved ?? [], index))"
        />
      </div>
    </div>
  </aside>
</template>

<style scoped>
.builder-rail-eyebrow {
  margin-bottom: 11px;
}
.builder-rail-group {
  margin-top: 24px;
}
.builder-rail-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.builder-rail-saved {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.builder-rail-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: left;
  color: var(--k-ink-2);
}
/* A phone has no room beside the sentence: the rail goes above it, its fields in rows. */
@media (max-width: 767.98px) {
  .builder-rail {
    width: auto;
    border-right: 0;
    border-bottom: 1px solid var(--k-border);
    padding: 20px;
  }
  .builder-rail-list {
    flex-direction: row;
    flex-wrap: wrap;
  }
  .builder-rail-list .k-rail-row {
    width: auto;
  }
  .builder-rail-group {
    margin-top: 18px;
  }
}
</style>
