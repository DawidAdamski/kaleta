<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Adds a rule, or edits the one it is given. What may be saved is the API's to say. */
import { Notify } from 'quasar';
import { reactive } from 'vue';
import { api } from '../../api/client';
import CategoryPicker from '../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

const props = defineProps<{
  rule: components['schemas']['CategorisationRuleResponse'] | null;
  categories: readonly components['schemas']['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
/** The priority is text while it is typed. */
const form = reactive({ pattern: '', category: null as number | null, active: true, priority: '' });
const { clear, errorProps } = useFieldErrors(['pattern', 'category_id', 'priority'], open);

function reset(): void {
  clear();
  form.pattern = props.rule?.pattern ?? '';
  form.category = props.rule?.category_id ?? null;
  form.active = props.rule?.is_active ?? true;
  form.priority = String(props.rule?.priority ?? 0);
}

function send() {
  const body = {
    pattern: form.pattern,
    // 0 is no category: the API answers that one is required.
    category_id: form.category ?? 0,
    match_mode: props.rule?.match_mode ?? ('contains' as const),
    is_active: form.active,
    // An empty field is 0.
    priority: Number(form.priority),
  };
  return props.rule === null
    ? api.POST('/api/v1/categorisation-rules/', { body })
    : api.PUT('/api/v1/categorisation-rules/{rule_id}', {
        params: { path: { rule_id: props.rule.id } },
        body,
      });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.rule === null ? t('rules.created') : t('rules.updated');
  const { response } = await send();
  if (response.ok) Notify.create({ type: 'positive', message });
  else if (response.status !== 404) return false;
  // 404: the rule is gone, or the category. Both lists are old then.
  emit('changed');
  // Without the rule there is nothing left to edit; another category can be picked.
  return errorProps('category_id').error === null;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :width="480"
    :title="rule === null ? t('rules.add') : t('rules.edit')"
    :save="save"
    @reset="reset"
  >
    <q-input
      v-model="form.pattern"
      :label="t('rules.pattern')"
      :placeholder="t('rules.pattern_hint')"
      v-bind="errorProps('pattern')"
    />
    <div class="spa-text-body k-muted">{{ t('rules.match_mode_contains') }}</div>
    <category-picker
      v-model="form.category"
      :options="categories"
      v-bind="errorProps('category_id')"
    />
    <q-toggle v-model="form.active" class="rule-active" :label="t('rules.active')" />
    <q-input
      v-model="form.priority"
      type="number"
      step="1"
      :label="t('rules.priority')"
      v-bind="errorProps('priority')"
    />
  </form-dialog>
</template>

<style scoped>
.rule-active {
  align-self: flex-start;
}
</style>
