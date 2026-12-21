<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One file from the member's device, chosen with a button or dropped on the field.
 *
 * It sends nothing: the screen does, with `sendFile` of `api/client.ts`. A file whose
 * name or size cannot work is refused here at once; what is inside is the API's to
 * judge, and its refusal comes in as `error`, from `errorProps`.
 */
import { computed, ref, useId, useTemplateRef } from 'vue';
import { t } from '../i18n';

const props = defineProps<{
  label: string;
  /** What the API takes, from `generated/shared.ts`. */
  accepts: {
    readonly suffixes: readonly string[];
    readonly formats: string;
    readonly maxBytes: number;
  };
  error?: true | null;
  errorMessage?: string;
}>();
const file = defineModel<File | null>({ required: true });
const input = useTemplateRef('input');
const refused = ref('');
const noteId = useId();
const limit = computed(() => props.accepts.maxBytes / (1024 * 1024));
const message = computed(() => refused.value || (props.error ? props.errorMessage : ''));

function problemOf(chosen: File): string {
  const { suffixes, formats, maxBytes } = props.accepts;
  const name = chosen.name.toLowerCase();
  if (!suffixes.some((suffix) => name.endsWith(suffix))) {
    return t('errors.field.file_format', { formats });
  }
  if (chosen.size > maxBytes) return t('errors.field.file_too_large', { limit: limit.value });
  return '';
}

function take(files: FileList | null | undefined): void {
  const chosen = files?.[0];
  if (chosen === undefined) return;
  refused.value = problemOf(chosen);
  if (refused.value === '') file.value = chosen;
}

function onChange(event: Event): void {
  const target = event.target as HTMLInputElement;
  take(target.files);
  // The same file again, corrected meanwhile, must be a change as well.
  target.value = '';
}
</script>

<template>
  <div class="spa-file" @dragover.prevent @drop.prevent="take($event.dataTransfer?.files)">
    <!-- The button is what one sees, reaches with the keyboard and hears the name of. -->
    <input ref="input" type="file" hidden :accept="accepts.suffixes.join()" @change="onChange" />
    <q-btn
      outline
      color="primary"
      icon="upload"
      :label="label"
      :aria-describedby="noteId"
      @click="input?.click()"
    />
    <div :id="noteId" class="spa-text-small">
      <div class="spa-file-name k-muted">
        {{ file?.name ?? t('common.file_hint', { formats: accepts.formats, limit }) }}
      </div>
      <div v-if="message" class="text-negative" role="alert">{{ message }}</div>
    </div>
  </div>
</template>

<style scoped>
.spa-file {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}
.spa-file-name {
  overflow-wrap: anywhere;
}
</style>
