<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The dashboard (artboards `1c`, `1d`, `1f`): the member's layout of widgets, a
 * grid on a wide window and stacked bands on a phone, and the Customize dialog.
 *
 * The layout is the member's (`GET /dashboard/layout`), so it follows them to
 * another browser. The page draws as soon as it is known; every widget then asks
 * for its own data, and a slow one holds up no other (KAL-DSH-013). Which widgets a
 * phone band shows comes from that layout too, as on the old page (KAL-DSH-007).
 *
 * On a phone the hero is the first thing on the page (`1f`), so Customize waits at
 * the foot of the bands rather than on a row above it.
 *
 * What this screen does not take from its artboards, and why:
 * - the header, the sidebar and the phone's tab bar belong to the shell
 *   (`web/src/shell`), drawn the same for every screen. They are outside plan
 *   `spa-insight-wave-c` by the coordinator's call for this wave, and a change there
 *   would change every ported screen's picture, not this one's. So the sidebar keeps
 *   `.spa-nav`'s 16px between entries where `1c` draws 3px;
 * - the phone tab bar keeps its 44px accent add button, flat in the bar, where `1f`
 *   draws a raised 52px ink one: `restyle-fidelity-shell-dashboard` (archived) left
 *   the phone shell out of scope and recorded this for the plan that next opens it;
 * - the title is `spa-text-title`, 32px, where `1c` draws 34px: the type scale has no
 *   34px step.
 */
import { useQuasar } from 'quasar';
import { computed, ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import CustomizeDialog from './CustomizeDialog.vue';
import DashboardBands from './DashboardBands.vue';
import DashboardGrid from './DashboardGrid.vue';
import { periodEyebrow } from './dashboardText';
import type { LayoutEntry } from './layoutMoves';

type Layout = components['schemas']['DashboardLayoutResponse'];

/** Below this the dashboard is the phone's bands (the tab bar's breakpoint). */
const PHONE_WIDTH = 768;

const $q = useQuasar();
const phone = computed(() => $q.screen.width < PHONE_WIDTH);

const answer = useAnswer(() => api.GET('/api/v1/dashboard/layout'));
/** What the grid shows; ahead of the server while a move is being saved. */
const entries = shallowRef<readonly LayoutEntry[]>([]);
const layout = shallowRef<Layout | null>(null);

function show(next: Layout): void {
  layout.value = next;
  entries.value = next.entries;
}
watch(answer.value, (next) => {
  if (next !== null) show(next);
});

/** The layout as the grid has it now, for the Customize dialog. */
const current = computed(() =>
  layout.value === null ? null : { ...layout.value, entries: [...entries.value] },
);

const editing = ref(false);
const customizing = ref(false);

/** Saves run one after another, so the last move is the one kept. */
let saving: Promise<void> = Promise.resolve();
function save(): void {
  const body = { entries: entries.value.map(({ id, cols, rows }) => ({ id, cols, rows })) };
  saving = saving.then(async () => {
    const { data } = await api.PUT('/api/v1/dashboard/layout', { body });
    // A refusal has been shown; the grid goes back to what the server keeps.
    if (data === undefined) await answer.reload();
    else if (layout.value !== null) layout.value = { ...layout.value, bands: data.bands };
  });
}
</script>

<template>
  <load-failed v-if="layout === null && answer.failed.value" @retry="answer.reload" />
  <div v-else class="dash-screen">
    <div v-if="!phone" class="dash-title-row">
      <div class="dash-title">
        <div v-if="layout !== null" class="k-eyebrow dash-eyebrow">
          {{ periodEyebrow(layout.today) }}
        </div>
        <h2 class="k-page-title spa-text-title">{{ t('dashboard.title') }}</h2>
      </div>
      <div class="dash-actions">
        <q-btn
          flat
          no-caps
          dense
          class="k-title-action"
          icon="drag_indicator"
          :label="
            editing ? t('dashboard_widgets.done_editing') : t('dashboard_widgets.edit_layout')
          "
          :aria-pressed="editing"
          :disable="layout === null"
          @click="editing = !editing"
        />
        <q-btn
          flat
          no-caps
          dense
          class="k-title-action"
          icon="tune"
          :label="t('dashboard_widgets.customize')"
          :disable="layout === null"
          @click="customizing = true"
        />
      </div>
    </div>

    <template v-if="layout !== null">
      <template v-if="phone">
        <dashboard-bands :layout="layout" />
        <div class="dash-actions">
          <q-btn
            flat
            no-caps
            dense
            class="k-title-action"
            icon="tune"
            :label="t('dashboard_widgets.customize')"
            @click="customizing = true"
          />
        </div>
      </template>
      <template v-else>
        <div v-if="editing" class="k-warning-strip dash-edit-banner spa-text-body" role="status">
          <q-icon name="info" size="xs" />
          <span>{{ t('dashboard_widgets.edit_banner') }}</span>
        </div>
        <dashboard-grid
          v-model="entries"
          :catalogue="layout.catalogue"
          :editing="editing"
          @save="save"
        />
      </template>
      <customize-dialog
        v-if="current !== null"
        v-model="customizing"
        :layout="current"
        @changed="show"
      />
    </template>
  </div>
</template>

<style scoped>
.dash-screen {
  display: flex;
  flex-direction: column;
  gap: 28px;
  width: 100%;
}
.dash-title-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.dash-title {
  display: flex;
  flex-direction: column;
  margin-bottom: -2px;
}
.dash-title .k-page-title {
  margin: 0;
}
.dash-eyebrow {
  margin-bottom: 6px;
}
.dash-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.dash-actions .k-title-action :deep(.q-btn__content) {
  gap: 7px;
}
.dash-actions .k-title-action :deep(.q-icon.on-left) {
  margin-right: 0;
}
.dash-edit-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  border-radius: 4px;
  margin-bottom: -16px;
}
</style>

<style>
/* The old page's own column: full width, `k-dash-page`'s padding (artboard `1c`). */
.spa-page:has(.dash-screen) {
  max-width: none;
}
@media (min-width: 768px) {
  .spa-page:has(.dash-screen) {
    padding: 36px 40px 44px;
  }
}
</style>
