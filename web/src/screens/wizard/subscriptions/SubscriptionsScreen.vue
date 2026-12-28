<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Subscriptions panel. One read gives everything it shows; every action asks the
 * API and reads it again. `?focus=<id>` scrolls to that subscription and marks it.
 */
import { Notify } from 'quasar';
import { computed, nextTick, ref, shallowRef, watch } from 'vue';
import { useRoute } from 'vue-router';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import AppLink from '../../../shell/AppLink.vue';
import { useSessionStore } from '../../../stores/session';
import CancelDialog from './CancelDialog.vue';
import CandidateRow from './CandidateRow.vue';
import RefileDialog from './RefileDialog.vue';
import SubscriptionForm, { type Refile } from './SubscriptionForm.vue';
import SubscriptionRow from './SubscriptionRow.vue';
import TrackDialog from './TrackDialog.vue';
import { dayText, daysAwayText } from './subscriptionText';

type Schemas = components['schemas'];
type Sub = Schemas['SubscriptionPanelItem'];
type Candidate = Schemas['SubscriptionCandidateResponse'];

const session = useSessionStore().current();
const window_days = session.subscriptions_detector_days;
const route = useRoute();

const {
  value: panel,
  failed,
  reload,
} = useAnswer(() => api.GET('/api/v1/subscriptions/panel', { params: { query: { window_days } } }));

/**
 * The tree is set up by an explicit write, once, when the read says it is not ready.
 * The panel waits for it, so that its categories are the ones a track or an edit offers.
 */
const settingUp = ref(false);
const setUpOnce = ref(false);
watch(panel, async (now) => {
  if (now === null || now.tree_ready || setUpOnce.value) return;
  setUpOnce.value = true;
  settingUp.value = true;
  try {
    const { response } = await api.POST('/api/v1/subscriptions/category-tree', {
      body: { language: session.language },
    });
    if (response.ok) await reload();
  } finally {
    settingUp.value = false;
  }
});

const focusId = computed(() => {
  const raw = route.query.focus;
  const id = Number(Array.isArray(raw) ? raw[0] : raw);
  return Number.isInteger(id) && id > 0 ? id : null;
});
let focusShown = false;
watch(panel, async (now) => {
  if (now === null || focusShown || focusId.value === null) return;
  focusShown = true;
  await nextTick();
  document.getElementById(`subscription-${focusId.value}`)?.scrollIntoView({ block: 'center' });
});

const formOpen = ref(false);
const trackOpen = ref(false);
const cancelOpen = ref(false);
const deleteOpen = ref(false);
const refileOpen = ref(false);
const subject = shallowRef<Sub | null>(null);
const candidate = shallowRef<Candidate | null>(null);
const refile = shallowRef<Refile | null>(null);
/** An action under way: a second click waits for the first answer. */
const busy = ref(false);

const categories = computed(() => panel.value?.categories ?? []);
const refileCategory = computed(
  () => categories.value.find((option) => option.id === refile.value?.categoryId)?.label ?? '',
);

function openForm(sub: Sub | null): void {
  subject.value = sub;
  formOpen.value = true;
}

function startRefile(next: Refile): void {
  refile.value = next;
  refileOpen.value = true;
}

async function once(act: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await act();
    // Also after a refusal: what was acted on may have changed meanwhile.
    await reload();
  } finally {
    busy.value = false;
  }
}

function path(sub: Sub) {
  return { params: { path: { sub_id: sub.id } } };
}

function mute(sub: Sub): Promise<void> {
  return once(async () => {
    const { response } = await api.POST('/api/v1/subscriptions/{sub_id}/mute', path(sub));
    if (response.ok) Notify.create({ type: 'positive', message: t('subscriptions.muted') });
  });
}

function reactivate(sub: Sub): Promise<void> {
  return once(async () => {
    const { response } = await api.POST('/api/v1/subscriptions/{sub_id}/reactivate', path(sub));
    if (response.ok) Notify.create({ type: 'positive', message: t('subscriptions.reactivated') });
  });
}

function askToCancel(sub: Sub): void {
  subject.value = sub;
  cancelOpen.value = true;
}

function askToDelete(sub: Sub): void {
  subject.value = sub;
  deleteOpen.value = true;
}

function remove(): Promise<void> {
  const sub = subject.value;
  if (sub === null) return Promise.resolve();
  return once(async () => {
    const { response } = await api.DELETE('/api/v1/subscriptions/{sub_id}', path(sub));
    if (response.ok) Notify.create({ type: 'positive', message: t('subscriptions.deleted') });
  });
}

function track(found: Candidate): void {
  candidate.value = found;
  trackOpen.value = true;
}

function plan(found: Candidate): Promise<void> {
  return once(async () => {
    const { response } = await api.POST('/api/v1/subscriptions/candidates/plan', {
      body: { key: found.key, window_days },
    });
    if (response.ok) {
      Notify.create({
        type: 'positive',
        message: t('subscriptions.planned_created', { name: found.name }),
      });
    }
  });
}

function dismiss(found: Candidate): Promise<void> {
  return once(async () => {
    const { response } = await api.POST('/api/v1/subscriptions/candidates/dismiss', {
      body: { key: found.key, window_days },
    });
    if (response.ok) Notify.create({ type: 'info', message: t('subscriptions.dismissed_msg') });
  });
}
</script>

<template>
  <page-title :title="t('subscriptions.title')" :subtitle="t('subscriptions.subtitle')">
    <div v-if="panel" class="subs-totals">
      <q-badge color="primary" class="spa-text-body subs-count">
        {{ t('subscriptions.active_count', { count: panel.totals.active_count }) }}
      </q-badge>
      <div class="subs-sums">
        <div class="spa-text-subheading">
          {{
            t('subscriptions.total_monthly', { amount: figuresText(panel.totals.monthly_total) })
          }}
        </div>
        <div class="spa-text-small k-muted">
          {{ t('subscriptions.total_yearly', { amount: figuresText(panel.totals.yearly_total) }) }}
        </div>
      </div>
    </div>
  </page-title>
  <div class="subs-buttons">
    <app-link path="/categories" class="subs-link">
      <q-btn
        flat
        class="k-accent-text"
        size="sm"
        icon="category"
        :label="t('subscriptions.manage_categories')"
      />
    </app-link>
    <q-btn
      unelevated
      color="primary"
      size="sm"
      icon="add"
      :label="t('subscriptions.add')"
      @click="openForm(null)"
    />
  </div>
  <load-failed v-if="panel === null && failed" @retry="reload" />
  <template v-else-if="panel && !settingUp">
    <q-card flat class="k-surface subs-card">
      <div class="subs-card-head">
        <div>
          <h3 class="spa-text-heading k-heading">{{ t('subscriptions.by_category_heading') }}</h3>
          <div class="spa-text-body k-muted">{{ t('subscriptions.by_category_hint') }}</div>
        </div>
        <div v-if="panel.root_name" class="spa-text-small k-muted">
          {{ t('subscriptions.by_category_root', { name: panel.root_name }) }}
        </div>
      </div>
      <div v-if="panel.groups.length === 0" class="spa-text-body k-muted">
        {{ t('subscriptions.by_category_empty') }}
      </div>
      <q-expansion-item
        v-for="group in panel.groups"
        :key="group.category_id"
        dense
        icon="subscriptions"
        :label="
          t('subscriptions.by_category_group', {
            name: group.category_name,
            total: figuresText(group.total),
          })
        "
      >
        <div v-for="row in group.merchants" :key="row.label" class="subs-line">
          <span class="spa-text-body spa-grow">{{ row.label }}</span>
          <span class="spa-text-small k-muted subs-fixed">
            {{ t('subscriptions.by_category_charges', { count: row.charges }) }}
          </span>
          <span class="k-amount k-amount--out k-mono spa-text-body subs-fixed">
            {{ figuresText(row.total_spent) }}
          </span>
        </div>
      </q-expansion-item>
    </q-card>

    <q-card flat class="k-surface subs-card">
      <h3 class="spa-text-heading k-heading">{{ t('subscriptions.detector_heading') }}</h3>
      <div class="spa-text-body k-muted subs-hint">{{ t('subscriptions.detector_hint') }}</div>
      <div v-if="panel.candidates.length === 0" class="spa-text-body k-muted">
        {{ t('subscriptions.detector_empty') }}
      </div>
      <candidate-row
        v-for="found in panel.candidates"
        :key="found.key"
        :candidate="found"
        @track="track(found)"
        @plan="plan(found)"
        @dismiss="dismiss(found)"
      />
    </q-card>

    <q-card flat class="k-surface subs-card">
      <h3 class="spa-text-heading k-heading">{{ t('subscriptions.renewals_heading') }}</h3>
      <div v-if="panel.renewals.length === 0" class="spa-text-body k-muted">
        {{ t('subscriptions.renewals_empty') }}
      </div>
      <div v-for="renewal in panel.renewals" :key="renewal.subscription_id" class="subs-line">
        <span class="spa-text-small k-muted subs-date">{{ dayText(renewal.expected_at) }}</span>
        <span class="spa-text-body spa-grow subs-name">{{ renewal.name }}</span>
        <span class="spa-text-small k-muted subs-fixed">{{ daysAwayText(renewal.days_away) }}</span>
        <span class="k-amount k-amount--out k-mono spa-text-body subs-fixed">
          {{ figuresText(renewal.amount) }}
        </span>
      </div>
    </q-card>

    <q-card flat class="k-surface subs-card">
      <h3 class="spa-text-heading k-heading">{{ t('subscriptions.active_heading') }}</h3>
      <div v-if="panel.current.length === 0" class="spa-text-body k-muted">
        {{ t('subscriptions.active_empty') }}
      </div>
      <subscription-row
        v-for="sub in panel.current"
        :key="sub.id"
        :sub="sub"
        :focused="sub.id === focusId"
        @edit="openForm(sub)"
        @mute="mute(sub)"
        @cancel="askToCancel(sub)"
        @reactivate="reactivate(sub)"
        @delete="askToDelete(sub)"
      />
    </q-card>

    <q-card v-if="panel.cancelled.length" flat class="k-surface subs-card">
      <h3 class="spa-text-heading k-heading">{{ t('subscriptions.cancelled_heading') }}</h3>
      <subscription-row
        v-for="sub in panel.cancelled"
        :key="sub.id"
        :sub="sub"
        :focused="sub.id === focusId"
        @edit="openForm(sub)"
        @mute="mute(sub)"
        @cancel="askToCancel(sub)"
        @reactivate="reactivate(sub)"
        @delete="askToDelete(sub)"
      />
    </q-card>
  </template>

  <subscription-form
    v-model="formOpen"
    :sub="subject"
    :categories="categories"
    :window-days="window_days"
    @changed="reload"
    @refile="startRefile"
  />
  <track-dialog
    v-model="trackOpen"
    :candidate="candidate"
    :categories="categories"
    :window-days="window_days"
    @changed="reload"
  />
  <refile-dialog
    v-model="refileOpen"
    :refile="refile"
    :category-name="refileCategory"
    :window-days="window_days"
    @changed="reload"
  />
  <cancel-dialog v-model="cancelOpen" :sub="subject" @changed="reload" />
  <confirm-dialog
    v-model="deleteOpen"
    :title="t('subscriptions.confirm_delete_title')"
    :question="t('subscriptions.confirm_delete_body', { name: subject?.name ?? '' })"
    :action="{ label: t('subscriptions.confirm_delete_confirm'), icon: 'delete' }"
    @confirm="remove"
  />
</template>

<style scoped>
.subs-totals {
  display: flex;
  align-items: center;
  gap: 12px;
}
.subs-count {
  padding: 4px 12px;
}
.subs-sums {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
.subs-buttons {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  margin: 16px 0;
}
.subs-link {
  display: inline-flex;
  text-decoration: none;
}
.subs-card {
  display: flex;
  flex-direction: column;
  /* What a NiceGUI card puts between its children. */
  gap: 16px;
  margin-bottom: 16px;
  padding: 20px;
  border-radius: 12px;
}
/* A heading and the hint under it belong together. */
.subs-hint {
  margin-top: -12px;
}
.subs-card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.subs-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.subs-name {
  overflow-wrap: anywhere;
}
.subs-date {
  width: 96px;
}
.subs-fixed {
  width: 112px;
  text-align: right;
}
</style>
