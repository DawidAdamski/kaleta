<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Which widgets the dashboard shows. The order and the sizes are Edit layout's;
 * here the widgets that are on keep theirs, and one switched on comes last at its
 * default size (the API's). The two resets read the ticks as they are now, saved
 * or not (KAL-DSH-003).
 */
import { Notify } from 'quasar';
import { reactive, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { widgetTitle } from './dashboardText';
import type { WidgetId } from './widgets';

type Layout = components['schemas']['DashboardLayoutResponse'];
type Widget = components['schemas']['DashboardWidgetInfo'];

const props = defineProps<{ layout: Layout }>();
const emit = defineEmits<{ changed: [layout: Layout] }>();
const open = defineModel<boolean>({ required: true });

/** The widgets that are on, in their order, then those that are off, in the catalogue's. */
const rows = shallowRef<readonly Widget[]>([]);
const ticked = reactive(new Set<WidgetId>());
const busy = ref(false);

function reset(): void {
  const on = props.layout.entries.map((entry) => entry.id);
  const byId = new Map(props.layout.catalogue.map((widget) => [widget.id, widget]));
  rows.value = [
    ...on.flatMap((id) => byId.get(id) ?? []),
    ...props.layout.catalogue.filter((widget) => !on.includes(widget.id)),
  ];
  ticked.clear();
  on.forEach((id) => ticked.add(id));
}

function toggle(id: WidgetId, on: boolean): void {
  if (on) ticked.add(id);
  else ticked.delete(id);
}

function enabled(): WidgetId[] {
  return rows.value.filter((widget) => ticked.has(widget.id)).map((widget) => widget.id);
}

/** One write at a time; a second click while it runs is the first one's. */
async function write(
  send: () => Promise<{ data?: Layout | undefined }>,
  done: MessageKey,
): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    const { data } = await send();
    if (data === undefined) return;
    emit('changed', data);
    Notify.create({ type: 'positive', message: t(done) });
    open.value = false;
  } finally {
    busy.value = false;
  }
}

function save(): Promise<void> {
  const sizes = new Map(props.layout.entries.map((entry) => [entry.id, entry]));
  const entries = enabled().map((id) => sizes.get(id) ?? { id });
  return write(
    () => api.PUT('/api/v1/dashboard/layout', { body: { entries } }),
    'dashboard_widgets.saved',
  );
}

function resetLayout(): Promise<void> {
  return write(
    () =>
      api.POST('/api/v1/dashboard/layout/reset', {
        body: { kind: 'layout', enabled: enabled() },
      }),
    'dashboard_widgets.reset_layout_done',
  );
}

function resetWidgets(): Promise<void> {
  return write(
    () => api.POST('/api/v1/dashboard/layout/reset', { body: { kind: 'widgets' } }),
    'dashboard_widgets.reset_widgets_done',
  );
}
</script>

<template>
  <q-dialog
    v-model="open"
    :aria-label="t('dashboard_widgets.customize_title')"
    @before-show="reset"
  >
    <q-card class="customize-card">
      <h2 class="spa-text-heading">{{ t('dashboard_widgets.customize_title') }}</h2>
      <p class="spa-text-small k-muted customize-hint">
        {{ t('dashboard_widgets.customize_hint') }}
      </p>
      <form novalidate @submit.prevent="save">
        <div class="customize-list">
          <div
            v-for="widget in rows"
            :key="widget.id"
            class="customize-row"
            :data-customize-row="widget.id"
          >
            <q-checkbox
              :model-value="ticked.has(widget.id)"
              :aria-label="widgetTitle(widget)"
              @update:model-value="toggle(widget.id, $event)"
            />
            <q-icon :name="widget.icon" color="primary" size="16px" />
            <span class="spa-text-body spa-grow">{{ widgetTitle(widget) }}</span>
            <q-badge color="grey-6" class="spa-text-small"
              >{{ widget.default_size.cols }}×{{ widget.default_size.rows }}</q-badge
            >
          </div>
        </div>
        <div class="customize-actions">
          <div class="customize-group">
            <q-btn
              flat
              color="grey-7"
              icon="grid_view"
              :label="t('dashboard_widgets.reset_layout')"
              @click="resetLayout"
            >
              <q-tooltip>{{ t('dashboard_widgets.reset_layout_hint') }}</q-tooltip>
            </q-btn>
            <q-btn
              flat
              color="grey-7"
              icon="restart_alt"
              :label="t('dashboard_widgets.reset_widgets')"
              @click="resetWidgets"
            >
              <q-tooltip>{{ t('dashboard_widgets.reset_widgets_hint') }}</q-tooltip>
            </q-btn>
          </div>
          <div class="customize-group">
            <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
            <q-btn type="submit" color="primary" icon="check" :label="t('common.save')" />
          </div>
        </div>
      </form>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.customize-card {
  display: flex;
  flex-direction: column;
  width: 576px;
  max-width: 100%;
  padding: 16px;
}
.customize-hint {
  margin: 12px 0 16px;
}
.customize-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 24rem;
  overflow-y: auto;
}
.customize-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 8px;
  min-height: 58px;
  border: 1px solid var(--k-hairline);
  border-radius: 4px;
}
.customize-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 24px;
}
.customize-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
