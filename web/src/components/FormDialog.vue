<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A dialog with a form in it. Enter in a one-line field saves, once.
 *
 * `save` answers whether it worked; the dialog closes only then. `reset` comes
 * before each opening: that is when the fields get their first values. The button
 * says "Save" unless `action` names something else, and is off while `disable` is set.
 * The `actions` slot puts more buttons between "Cancel" and it; they are no submit buttons.
 * While `save` runs the dialog cannot be closed: its answer may still need the
 * open dialog, and a close would act on a request that has not been answered.
 */
import { ref } from 'vue';
import { t } from '../i18n';

const props = defineProps<{
  title: string;
  save: () => Promise<boolean>;
  width?: number;
  action?: { readonly label: string; readonly icon?: string; readonly disable?: boolean };
}>();
defineEmits<{ reset: [] }>();
const open = defineModel<boolean>({ required: true });
const saving = ref(false);

/** A held Enter submits again and again; only the first one counts. */
async function submit(): Promise<void> {
  if (saving.value || props.action?.disable) return;
  saving.value = true;
  try {
    if (await props.save()) open.value = false;
  } finally {
    saving.value = false;
  }
}

/** On Enter Quasar moves the focus to the submit button. Whoever mistyped is still in the field. */
function keepFocus(event: MouseEvent): void {
  Object.assign(event, { qAvoidFocus: true });
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="title" :persistent="saving" @before-show="$emit('reset')">
    <q-card class="spa-form-card" :style="{ width: `${width ?? 520}px` }">
      <h2 class="spa-text-heading">{{ title }}</h2>
      <!-- `novalidate`: the messages are Kaleta's own, translated, not the browser's. -->
      <form class="spa-form" novalidate @submit.prevent="submit" @click.capture="keepFocus">
        <slot />
        <div class="spa-dialog-actions">
          <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" :disable="saving" />
          <slot name="actions" />
          <q-btn
            color="primary"
            type="submit"
            :label="action?.label ?? t('common.save')"
            :icon="action?.icon"
            :disable="action?.disable"
          />
        </div>
      </form>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.spa-form-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}
.spa-form-title {
  margin: 0;
}
.spa-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
