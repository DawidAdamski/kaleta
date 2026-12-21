<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A dialog with a form in it. Enter in a one-line field saves, once.
 *
 * `save` answers whether it worked; the dialog closes only then. `reset` comes
 * before each opening: that is when the fields get their first values. The button
 * says "Save" unless `action` names something else. `restyled` is for a dialog whose
 * NiceGUI version has `DIALOG_TITLE`; the others have a bold title.
 */
import { ref } from 'vue';
import { t } from '../i18n';

const props = defineProps<{
  title: string;
  save: () => Promise<boolean>;
  width?: number;
  restyled?: boolean;
  action?: { readonly label: string; readonly icon: string };
}>();
defineEmits<{ reset: [] }>();
const open = defineModel<boolean>({ required: true });
const saving = ref(false);

/** A held Enter submits again and again; only the first one counts. */
async function submit(): Promise<void> {
  if (saving.value) return;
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
  <q-dialog v-model="open" :aria-label="title" @before-show="$emit('reset')">
    <q-card class="spa-form-card" :style="{ width: `${width ?? 520}px` }">
      <h2 class="spa-form-title" :class="{ 'spa-form-title--restyled': restyled }">{{ title }}</h2>
      <!-- `novalidate`: the messages are Kaleta's own, translated, not the browser's. -->
      <form class="spa-form" novalidate @submit.prevent="submit" @click.capture="keepFocus">
        <slot />
        <div class="spa-dialog-actions">
          <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
          <q-btn
            color="primary"
            type="submit"
            :label="action?.label ?? t('common.save')"
            :icon="action?.icon"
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
  font-size: 18px;
  font-weight: 700;
  line-height: 28px;
  letter-spacing: normal;
}
.spa-form-title--restyled {
  font-weight: 500;
}
.spa-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
