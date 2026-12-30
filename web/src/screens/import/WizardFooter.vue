<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * `Back` and `Continue to <step>`, or on Preview the import itself (artboard `2d`
 * draws them at the foot of the step's card). A Continue that refuses says why, in
 * the import's own words.
 */
import { t } from '../../i18n';

defineProps<{
  /** The step `Back` goes to does not exist: the reader is on the first one. */
  backDisabled: boolean;
  /** Where Continue goes, by its label; `null` on the last step. */
  next: string | null;
  canContinue: boolean;
  reason: string | null;
  /** On Preview: the import button's label, and whether it may run. */
  run?: { readonly label: string; readonly enabled: boolean } | null;
}>();
defineEmits<{ back: []; forward: []; run: [] }>();
</script>

<template>
  <div class="import-footer" data-wizard-footer>
    <q-btn
      outline
      no-caps
      class="import-footer__back k-import-text spa-strong"
      :label="t('import.back')"
      :disable="backDisabled"
      @click="$emit('back')"
    />
    <span class="import-footer__space" />
    <span v-if="reason" class="spa-text-small k-muted import-footer__reason" data-blocked-reason>{{
      reason
    }}</span>
    <q-btn
      v-if="run"
      unelevated
      no-caps
      icon="upload"
      class="import-footer__go k-import-text k-import-text--strong"
      :label="run.label"
      :disable="!run.enabled"
      data-import-run
      @click="$emit('run')"
    >
      <q-tooltip>{{ t('import.import_btn_tooltip') }}</q-tooltip>
    </q-btn>
    <q-btn
      v-else-if="next !== null"
      unelevated
      no-caps
      class="import-footer__go k-import-text k-import-text--strong"
      :label="t('import.continue_to', { step: next })"
      :disable="!canContinue"
      data-continue
      @click="$emit('forward')"
    />
  </div>
</template>

<style scoped>
.import-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 24px;
}
.import-footer__space {
  flex: 1;
}
.import-footer__reason {
  text-align: right;
}
.import-footer__back {
  border-radius: 8px;
  /* The artboard's 10px 18px inside a 1px border; Quasar draws the border on ::before. */
  padding: 0 19px;
  min-height: 37px;
  color: var(--k-ink-2);
}
.import-footer__back::before {
  border-color: var(--k-chip-dash);
}
.import-footer__go {
  border-radius: 8px;
  padding: 0 20px;
  /* As tall as Back beside it: the artboard's row stretches both to 37px. */
  min-height: 37px;
  background: var(--k-ink);
  color: var(--k-ground);
}
</style>
