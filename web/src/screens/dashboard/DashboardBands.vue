<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The phone dashboard (artboard `1f`): stacked bands in a fixed order, no grid and
 * no dragging. The API says which widgets go in which band; the first band opens
 * on the safe-to-spend answer and has no heading.
 */
import type { components } from '../../generated/api';
import { translated } from '../../i18n';
import { widgetTitle } from './dashboardText';
import WatchBand from './WatchBand.vue';
import WidgetCell from './WidgetCell.vue';

type Layout = components['schemas']['DashboardLayoutResponse'];
type WidgetId = components['schemas']['DashboardWidgetId'];

const props = defineProps<{ layout: Layout }>();

function size(id: WidgetId): { cols: number; rows: number } {
  const entry = props.layout.entries.find((one) => one.id === id);
  if (entry !== undefined) return entry;
  return props.layout.catalogue.find((one) => one.id === id)?.default_size ?? { cols: 2, rows: 2 };
}

function title(id: WidgetId): string {
  const found = props.layout.catalogue.find((one) => one.id === id);
  return found === undefined ? id : widgetTitle(found);
}
</script>

<template>
  <div class="dash-bands k-dash-bands">
    <section
      v-for="band in layout.bands"
      :key="band.band"
      class="dash-band"
      :data-band="band.band"
      :aria-label="translated(band.title_key) ?? band.band"
    >
      <div v-if="band.band !== 'now'" class="k-band-title" role="heading" aria-level="2">
        {{ translated(band.title_key) ?? band.band }}
      </div>
      <watch-band v-if="band.band === 'watch'" />
      <div v-for="id in band.widgets" :key="id" class="dash-band-widget" :data-widget-id="id">
        <widget-cell :id="id" :cols="size(id).cols" :rows="size(id).rows" :title="title(id)" />
      </div>
    </section>
  </div>
</template>

<style scoped>
/* `1f`'s rhythm: 16px between bands and between the widgets of one, the first widget
   14px under its band's rule, and the Latest rows 4px under theirs (each row is
   already 52px tall). */
.dash-bands {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
}
.dash-band {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
}
.dash-band > .k-band-title {
  margin-bottom: -2px;
}
.dash-band[data-band='latest'] > .k-band-title {
  margin-bottom: -12px;
}
.dash-band-widget {
  width: 100%;
  min-width: 0;
}
</style>
