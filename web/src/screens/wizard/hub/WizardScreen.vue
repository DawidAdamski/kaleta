<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Financial Wizard (artboard `3d`): the title, the one suggestion, what needs
 * attention, Setup as four done-cards, and the routines as one list. Every count and
 * rule is the API's (`/wizard/hub`); dismissals and the Setup section's state are kept
 * for this browser by the API too, where the NiceGUI pages read them.
 */
import { computed, nextTick, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import { t, tPlural } from '../../../i18n';
import type { components } from '../../../generated/api';
import AppLink from '../../../shell/AppLink.vue';
import AttentionPanel from './AttentionPanel.vue';
import MentorCard from './MentorCard.vue';
import { ROUTINES, routineShort, routineText, routineTitle } from './routines';
import SetupSection from './SetupSection.vue';

type MentorKey = components['schemas']['MentorKey'];

const hub = useAnswer(() => api.GET('/api/v1/wizard/hub'));
const route = useRoute();

const setupOpen = ref<boolean | null>(null);
watch(hub.value, (answer) => {
  if (answer !== null) setupOpen.value = answer.setup_open;
});

/** The dashboard's banner links to `#attention`: go there once it is drawn. */
watch(hub.value, async (answer, before) => {
  if (answer === null || before !== null || route.hash !== '#attention') return;
  await nextTick();
  document.getElementById('attention')?.scrollIntoView();
});

const eyebrow = computed(() => {
  const answer = hub.value.value;
  if (answer === null) return '';
  const left = t(answer.setup.all_done ? 'wizard.hero_eyebrow_done' : 'wizard.hero_eyebrow_setup');
  const right =
    answer.waiting > 0
      ? tPlural('wizard.hero_eyebrow_suggestions', answer.waiting)
      : t('wizard.hero_eyebrow_quiet');
  return `${left} · ${right}`;
});

async function toggleSetup(): Promise<void> {
  const next = !setupOpen.value;
  setupOpen.value = next;
  // Shown at once; kept for the next visit (KAL-SET-007).
  await api.PUT('/api/v1/wizard/setup-section', { body: { open: next } });
}

const dismissing = ref(false);
async function dismiss(key: MentorKey): Promise<void> {
  if (dismissing.value) return;
  dismissing.value = true;
  try {
    const { response } = await api.PUT('/api/v1/wizard/dismissals/{key}', {
      params: { path: { key } },
    });
    if (response.ok) await hub.reload();
  } finally {
    dismissing.value = false;
  }
}
</script>

<template>
  <load-failed v-if="hub.value.value === null && hub.failed.value" @retry="hub.reload" />
  <div v-else-if="hub.value.value !== null" class="wizard-hub">
    <div class="hub-hero">
      <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>{{ eyebrow }}</div>
      <h2 class="k-page-title spa-text-title">{{ t('wizard.title') }}</h2>
      <p class="k-ink-2 k-hub-intro hub-subtitle">{{ t('wizard.subtitle') }}</p>
      <p
        v-if="hub.value.value.in_household"
        class="k-ink-2 spa-text-body hub-household"
        data-testid="wizard-household"
      >
        {{ t('wizard.household_shared') }}
      </p>
    </div>

    <mentor-card
      v-if="hub.value.value.setup.all_done"
      :suggestion="hub.value.value.suggestion"
      :dismissing="dismissing"
      @dismiss="dismiss"
    />

    <attention-panel
      v-if="hub.value.value.attention.length"
      :sections="hub.value.value.attention"
    />

    <setup-section
      :setup="hub.value.value.setup"
      :open="setupOpen ?? false"
      @toggle="toggleSetup"
    />

    <section class="routines">
      <div class="k-section-rule">
        <span class="k-section-rule-title">{{ t('wizard.routines_title') }}</span>
        <!-- Only the ready count: every routine has a page, so the artboard's
             "· 8 not built yet" would always read "· 0" here. -->
        <span class="k-muted spa-text-small">
          {{ tPlural('wizard.routines_ready', ROUTINES.length) }}
        </span>
      </div>
      <div class="routine-grid">
        <div
          v-for="routine in ROUTINES"
          :key="routine.key"
          class="k-routine-row"
          :data-step="routine.key"
        >
          <q-icon :name="routine.icon" size="20px" class="k-ink-2 routine-icon" />
          <div class="routine-text">
            <div class="k-ink spa-text-body spa-strong k-routine-title">
              {{ t(routineTitle(routine.key)) }}
            </div>
            <div class="k-routine-desc">{{ t(routineShort(routine.key)) }}</div>
          </div>
          <!-- The row shows the short line; the whole description stays here. -->
          <q-tooltip>{{ t(routine.section) }} — {{ t(routineText(routine.key)) }}</q-tooltip>
          <app-link
            :path="routine.path"
            class="k-accent-text spa-text-small spa-strong routine-open"
          >
            {{ t('wizard.open') }}
          </app-link>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.wizard-hub {
  display: flex;
  flex-direction: column;
  gap: 26px;
}
.hub-hero {
  max-width: 640px;
}
.hub-subtitle {
  margin: 12px 0 0;
}
.hub-household {
  margin: 4px 0 0;
}
.routine-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 44px;
}
@media (max-width: 1023.98px) {
  .routine-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
.routines .k-section-rule {
  margin-bottom: 4px;
}
.routine-icon {
  flex: none;
}
.routine-text {
  flex: 1;
  min-width: 0;
}
.routine-open {
  flex: none;
  text-decoration: none;
}
</style>

<style>
/* The hub takes the wide, roomy page of the old one (`PAGE_ROOMY`, artboard `3d`). */
.spa-page:has(.wizard-hub) {
  max-width: 96rem;
}
@media (min-width: 768px) {
  .spa-page:has(.wizard-hub) {
    padding: 36px 40px 44px;
  }
}
</style>
