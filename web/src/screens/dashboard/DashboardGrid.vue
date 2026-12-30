<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The desktop grid (artboards `1c`, `1d`): four columns, each widget spanning the
 * columns and rows of its size. All of it drags while Edit layout is on; a focused
 * widget moves with Alt+Arrow at any time; the resize button steps through the
 * sizes the widget may take. Every change is saved as the whole layout.
 */
import { toRef } from 'vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { widgetTitle } from './dashboardText';
import { useGridEditing } from './gridEditing';
import { nextSize, resized, type LayoutEntry } from './layoutMoves';
import WidgetCell from './WidgetCell.vue';

type Widget = components['schemas']['DashboardWidgetInfo'];

const props = defineProps<{ catalogue: readonly Widget[]; editing: boolean }>();
const layout = defineModel<readonly LayoutEntry[]>({ required: true });
const emit = defineEmits<{ save: [] }>();

const cells = new Map<string, HTMLElement>();
function keep(id: string, element: unknown): void {
  if (element instanceof HTMLElement) cells.set(id, element);
  else cells.delete(id);
}

const editing = useGridEditing({
  layout,
  cell: (id) => cells.get(id) ?? null,
  editing: toRef(props, 'editing'),
  save: () => emit('save'),
});
const dragging = editing.dragging;

function widget(id: LayoutEntry['id']): Widget | undefined {
  return props.catalogue.find((entry) => entry.id === id);
}

function title(id: LayoutEntry['id']): string {
  const found = widget(id);
  return found === undefined ? id : widgetTitle(found);
}

function resize(entry: LayoutEntry): void {
  const allowed = widget(entry.id)?.allowed_sizes ?? [];
  if (allowed.length < 2) return;
  layout.value = resized(layout.value, entry.id, nextSize(entry, allowed));
  emit('save');
}
</script>

<template>
  <div id="dash-grid" class="dash-grid" :class="{ 'dash-grid--editing': props.editing }">
    <div
      v-for="entry in layout"
      :key="entry.id"
      :ref="(element) => keep(entry.id, element)"
      class="dash-cell"
      :class="{ 'dash-cell--dragging': dragging === entry.id }"
      :style="{ gridColumn: `span ${entry.cols}`, gridRow: `span ${entry.rows}` }"
      :data-widget-id="entry.id"
      :data-cols="entry.cols"
      :data-rows="entry.rows"
      role="group"
      :aria-label="title(entry.id)"
      tabindex="0"
      @pointerdown="editing.start($event, entry.id)"
      @pointermove="editing.move"
      @pointerup="editing.end"
      @pointercancel="editing.end"
      @keydown="editing.keydown($event, entry.id)"
    >
      <template v-if="props.editing">
        <q-icon
          name="drag_indicator"
          class="dash-handle k-muted"
          :title="t('dashboard_widgets.drag_hint')"
        />
        <icon-button
          v-if="(widget(entry.id)?.allowed_sizes.length ?? 0) > 1"
          icon="aspect_ratio"
          size="sm"
          class="dash-resize k-muted"
          :name="t('dashboard_widgets.resize_widget')"
          @click="resize(entry)"
        />
      </template>
      <widget-cell :id="entry.id" :cols="entry.cols" :rows="entry.rows" :title="title(entry.id)" />
    </div>
  </div>
</template>

<style scoped>
.dash-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  grid-auto-rows: minmax(120px, auto);
  gap: 20px;
  width: 100%;
}
.dash-cell {
  position: relative;
  min-height: 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.dash-cell > :deep(:not(.dash-handle):not(.dash-resize)) {
  flex: 1 1 auto;
}
.dash-cell:focus-visible {
  outline: 2px solid var(--k-accent);
  outline-offset: 4px;
  border-radius: 10px;
}
.dash-grid--editing .dash-cell {
  outline: 1px dashed var(--k-border-strong);
  outline-offset: 4px;
  border-radius: 10px;
  cursor: grab;
  touch-action: none;
  user-select: none;
}
.dash-grid--editing .dash-cell--dragging {
  opacity: 0.55;
  cursor: grabbing;
}
.dash-handle,
.dash-resize {
  position: absolute;
  top: 6px;
  z-index: 5;
  border-radius: 6px;
  background: var(--k-surface-sunken);
}
.dash-handle {
  right: 6px;
  padding: 2px 4px;
  pointer-events: none;
}
.dash-resize {
  right: 36px;
}
</style>
