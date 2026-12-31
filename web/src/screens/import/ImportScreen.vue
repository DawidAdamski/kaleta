<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The import wizard (artboard `2d`): six steps, one on screen, over a queue of
 * statement files that lives in this browser only. The server parses each file and
 * keeps nothing; leaving the page drops the queue, so the page asks first.
 */
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue';
import { onBeforeRouteLeave, useRouter } from 'vue-router';
import { api } from '../../api/client';
import { useAnswer, useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import IconButton from '../../components/IconButton.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import { t, tPlural, translated } from '../../i18n';
import { countText } from '../../money';
import { useSessionStore } from '../../stores/session';
import ConfirmStep from './ConfirmStep.vue';
import FormatStep from './FormatStep.vue';
import MappingStep from './MappingStep.vue';
import { accountOptions, categoryOptions } from './options';
import PreviewStep from './PreviewStep.vue';
import { ImportQueue, type Mapping, type SettingsPatch } from './queue';
import type { Profile } from './queuedFile';
import SettingsStep from './SettingsStep.vue';
import StepLine from './StepLine.vue';
import UploadStep from './UploadStep.vue';
import WizardFooter from './WizardFooter.vue';
import {
  STEP_CONFIRM,
  STEP_FORMAT,
  STEP_LABEL_KEYS,
  STEP_MAPPING,
  STEP_PREVIEW,
  STEP_SETTINGS,
  STEP_UPLOAD,
  canContinue,
  nextStep,
  prevStep,
} from './wizard';

const session = useSessionStore();
const preferences = () => {
  const current = session.current();
  return {
    skipDuplicates: current.import_skip_duplicates_default,
    pairingDays: current.transfer_pairing_days,
  };
};

const limits = useAnswer(() => api.GET('/api/v1/imports/profiles'));
const coverage = useList(() =>
  api.GET('/api/v1/accounts/', { params: { query: { order: 'activity' } } }),
);
const accountsByName = useList(() => api.GET('/api/v1/accounts/'));
const categories = useList(() => api.GET('/api/v1/categories/options'));
const runs = useList(() => api.GET('/api/v1/imports/runs'));

const queue = new ImportQueue(preferences);
const { active, viewed, walkable, reachable } = queue;

const accounts = computed(() => accountOptions(accountsByName.items.value ?? []));
const expenseCategories = computed(() => categoryOptions(categories.items.value ?? [], 'expense'));
const incomeCategories = computed(() => categoryOptions(categories.items.value ?? [], 'income'));
const profile = computed(() => active.value?.profile ?? queue.defaultProfile.value);
/**
 * The page is drawn once what every step reads is there, so that nothing jumps and a
 * file is never dropped before the limits it is checked against are known.
 */
const ready = computed(
  () =>
    limits.value.value !== null &&
    coverage.items.value !== null &&
    accountsByName.items.value !== null &&
    categories.items.value !== null &&
    runs.items.value !== null,
);
const failed = computed(
  () =>
    limits.failed.value ||
    coverage.failed.value ||
    accountsByName.failed.value ||
    categories.failed.value ||
    runs.failed.value,
);

function retry(): void {
  for (const answer of [limits, coverage, accountsByName, categories, runs]) {
    if (answer.failed.value) void answer.reload();
  }
}

const input = useTemplateRef('input');
const accepted = computed(() => limits.value.value?.accepted_extensions.join(',') ?? '');

function picked(event: Event): void {
  const target = event.target as HTMLInputElement;
  const chosen = [...(target.files ?? [])];
  // The same file again must be a change as well.
  target.value = '';
  void drop(chosen);
}

async function drop(files: File[]): Promise<void> {
  const found = limits.value.value;
  if (found === null || files.length === 0) return;
  await queue.addAll(files, found);
}

// ── The header and the footer ────────────────────────────────────────────

const eyebrow = computed(() => {
  const file = active.value;
  if (file === null) return null;
  const rows = file.parse?.inspection?.total_rows ?? file.parse?.row_count ?? 0;
  return tPlural('import.rows_count', rows, { count: countText(rows) });
});

const fileIndex = computed(() => queue.files.value.findIndex((f) => f.id === active.value?.id));
const showSwitcher = computed(
  () =>
    [STEP_MAPPING, STEP_SETTINGS, STEP_PREVIEW].includes(viewed.value) &&
    queue.files.value.length >= 2,
);

function selectAt(index: number): void {
  const file = queue.files.value[index];
  if (file !== undefined) queue.select(file.id);
}

const nextLabel = computed(() => {
  if (viewed.value === STEP_CONFIRM) return null;
  const next = nextStep(viewed.value, walkable.value);
  const step = next === viewed.value ? viewed.value + 1 : next;
  const key = STEP_LABEL_KEYS[step];
  // The step's name stands inside a sentence: "Continue to settings".
  return key === undefined ? null : t(key).toLocaleLowerCase();
});

/** Why Continue cannot leave this step, in the page's own words; `null` when it can. */
const blockedReason = computed(() => {
  const here = viewed.value;
  if (here < reachable.value || here >= STEP_CONFIRM) return null;
  const file = active.value;
  if (file === null) return t('import.blocked_no_file');
  const readiness = file.parse?.readiness;
  if (here === STEP_SETTINGS && readiness?.reason_key) {
    return translated(readiness.reason_key, readiness.reason_params) ?? readiness.reason_key;
  }
  return file.statusMsg || t('import.blocked_step');
});

const run = computed(() => {
  if (viewed.value !== STEP_PREVIEW) return null;
  const ready = queue.readyCount.value;
  const label =
    ready <= 0
      ? t('import.import_btn_zero')
      : ready === 1
        ? t('import.import_btn_one')
        : t('import.import_btn_many', { count: ready });
  return { label, enabled: ready > 0 && !queue.importing.value };
});

const footer = computed(() => ({
  backDisabled: prevStep(viewed.value, walkable.value) === viewed.value,
  next: nextLabel.value,
  canContinue: canContinue(viewed.value, reachable.value, walkable.value),
  reason: blockedReason.value,
  run: run.value,
}));

// ── What the steps ask of the queue ──────────────────────────────────────

async function afterRun(): Promise<void> {
  await Promise.all([coverage.reload(), runs.reload(), accountsByName.reload()]);
}

function importAll(): void {
  void queue.importAll(afterRun);
}

function importAgain(id: string): void {
  const file = queue.files.value.find((f) => f.id === id);
  if (file !== undefined) void queue.importAgain(file, afterRun);
}

function changeMapping(mapping: Mapping): void {
  if (active.value !== null) void queue.changeMapping(active.value, mapping);
}

function changeSettings(patch: SettingsPatch): void {
  if (active.value !== null) void queue.changeSettings(active.value, patch);
}

// ── Leaving ──────────────────────────────────────────────────────────────

declare global {
  interface Window {
    /** Armed while leaving would drop files; the tests look for it. */
    __kaletaImportLeaveGuard?: (event: BeforeUnloadEvent) => void;
  }
}

function arm(wanted: boolean): void {
  const armed = window.__kaletaImportLeaveGuard;
  if (wanted && armed === undefined) {
    const guard = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.__kaletaImportLeaveGuard = guard;
    window.addEventListener('beforeunload', guard);
  } else if (!wanted && armed !== undefined) {
    window.removeEventListener('beforeunload', armed);
    delete window.__kaletaImportLeaveGuard;
  }
}

watch(queue.guarded, arm, { immediate: true });
onBeforeUnmount(() => arm(false));

const router = useRouter();
const leaveOpen = ref(false);
/** Where the reader asked to go while files were waiting; the question is about it. */
let pending: string | null = null;
let leaving = false;

onBeforeRouteLeave((to) => {
  if (leaving || !queue.guarded.value) return true;
  pending = to.fullPath;
  leaveOpen.value = true;
  return false;
});

function leave(): void {
  if (pending === null) return;
  leaving = true;
  void router.push(pending);
}
</script>

<template>
  <load-failed v-if="!ready && failed" @retry="retry" />
  <div v-else-if="ready" class="import-screen">
    <input
      ref="input"
      type="file"
      multiple
      hidden
      :accept="accepted"
      data-import-input
      @change="picked"
    />
    <div>
      <div class="k-eyebrow k-page-eyebrow import-screen__eyebrow" data-page-eyebrow>
        <template v-if="active && eyebrow">
          <span>{{ active.filename }} ·</span> <span>{{ eyebrow }}</span>
        </template>
        <template v-else>{{ t('import.eyebrow_no_file') }}</template>
      </div>
      <h2 class="k-page-title spa-text-title">{{ t('import.title') }}</h2>
    </div>

    <step-line
      :current="reachable"
      :viewed="viewed"
      :walkable="walkable"
      @step="(step: number) => queue.goto(step)"
    />

    <div v-if="showSwitcher" class="import-screen__switcher" data-file-switcher>
      <icon-button
        icon="chevron_left"
        :name="t('common.previous')"
        :tooltip="false"
        color="primary"
        :disable="fileIndex <= 0"
        @click="selectAt(fileIndex - 1)"
      />
      <span class="spa-text-body k-muted">{{
        t('import.file_n_of_m', { n: fileIndex + 1, m: queue.files.value.length })
      }}</span>
      <icon-button
        icon="chevron_right"
        :name="t('common.next')"
        :tooltip="false"
        color="primary"
        :disable="fileIndex >= queue.files.value.length - 1"
        @click="selectAt(fileIndex + 1)"
      />
    </div>

    <!-- Format and Upload stay drawn when another step is on screen: the queue is
         there, and its rows are what the rest of the page counts on. -->
    <div v-show="viewed === STEP_FORMAT" class="import-screen__panel" data-step-panel="1">
      <format-step
        :profiles="limits.value.value?.profiles ?? []"
        :chosen="profile"
        :accounts="coverage.items.value"
        :runs="runs.items.value"
        @choose="(key: Profile) => queue.chooseProfile(key)"
      >
        <wizard-footer
          v-if="viewed === STEP_FORMAT"
          v-bind="footer"
          @back="queue.goBack()"
          @forward="queue.goForward()"
        />
      </format-step>
    </div>

    <div v-show="viewed === STEP_UPLOAD" class="import-screen__panel" data-step-panel="2">
      <upload-step
        :files="queue.files.value"
        :active="active"
        :profile="profile"
        :accounts="accounts"
        :bulk-account-id="queue.bulkAccountId.value"
        :importing="queue.importing.value"
        @pick="input?.click()"
        @drop="drop"
        @select="(id: string) => queue.select(id)"
        @remove="(id: string) => queue.remove(id)"
        @again="importAgain"
        @bulk="(id: number | null) => queue.chooseBulkAccount(id)"
      >
        <wizard-footer
          v-if="viewed === STEP_UPLOAD"
          v-bind="footer"
          @back="queue.goBack()"
          @forward="queue.goForward()"
        />
      </upload-step>
    </div>

    <div v-if="viewed === STEP_MAPPING && active" class="import-screen__panel" data-step-panel="3">
      <mapping-step :file="active" @change="changeMapping">
        <wizard-footer v-bind="footer" @back="queue.goBack()" @forward="queue.goForward()" />
      </mapping-step>
    </div>

    <div
      v-else-if="viewed === STEP_SETTINGS && active"
      class="import-screen__panel"
      data-step-panel="4"
    >
      <settings-step
        :file="active"
        :accounts="accounts"
        :expense-categories="expenseCategories"
        :income-categories="incomeCategories"
        @change="changeSettings"
      >
        <wizard-footer v-bind="footer" @back="queue.goBack()" @forward="queue.goForward()" />
      </settings-step>
    </div>

    <div
      v-else-if="viewed === STEP_PREVIEW && active"
      class="import-screen__panel"
      data-step-panel="5"
    >
      <preview-step :file="active" :max-rows="limits.value.value?.max_rows ?? null">
        <wizard-footer
          v-bind="footer"
          @back="queue.goBack()"
          @forward="queue.goForward()"
          @run="importAll"
        />
      </preview-step>
    </div>

    <div v-else-if="viewed === STEP_CONFIRM" class="import-screen__panel" data-step-panel="6">
      <confirm-step
        :files="queue.files.value"
        :finished="queue.runFinished.value"
        :window="queue.transferWindow.value"
        :pairing-days="session.current().transfer_pairing_days"
        :tolerance="session.current().transfer_amount_tolerance"
        :importing="queue.importing.value"
        @start-new="queue.startNew()"
        @again="importAgain"
      >
        <wizard-footer v-bind="footer" @back="queue.goBack()" @forward="queue.goForward()" />
      </confirm-step>
    </div>

    <confirm-dialog
      v-model="leaveOpen"
      :title="t('import.leave_title')"
      :question="t('import.leave_body')"
      :action="{ label: t('import.leave_action'), icon: 'logout' }"
      @confirm="leave"
    />
  </div>
</template>

<style scoped>
.import-screen {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
.import-screen__eyebrow {
  margin-bottom: 6px;
}
.import-screen__switcher {
  display: flex;
  align-items: center;
  gap: 8px;
}
.import-screen__panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>

<style>
/* The import takes the wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.import-screen) {
  max-width: 96rem;
}
</style>
