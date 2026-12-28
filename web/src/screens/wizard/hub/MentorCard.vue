<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The one suggestion, above everything else, or a quiet line when there is none. */
import type { components } from '../../../generated/api';
import { t, translated } from '../../../i18n';
import { useLinkTo } from '../budget-builder/links';

type Suggestion = components['schemas']['MentorSuggestionResponse'];

defineProps<{ suggestion: Suggestion | null; dismissing: boolean }>();
defineEmits<{ dismiss: [key: Suggestion['key']] }>();
const linkTo = useLinkTo();
</script>

<template>
  <section class="k-surface k-card-feature k-accent-rule mentor">
    <q-icon name="lightbulb" size="26px" class="k-accent-text mentor-icon" />
    <div class="mentor-body">
      <div v-if="suggestion === null" class="mentor-quiet">
        <q-icon name="check_circle" size="1.1rem" class="k-trend--pos" />
        <span class="k-ink-2 spa-text-small">{{ t('wizard.mentor_all_quiet') }}</span>
      </div>
      <template v-else>
        <div class="k-mentor-eyebrow">{{ t('wizard.mentor_heading') }}</div>
        <div class="k-ink spa-text-heading k-mentor-title mentor-title">
          {{ translated(suggestion.title_key, suggestion.params) }}
        </div>
        <div class="k-ink-2 k-mentor-text mentor-text">
          {{ translated(suggestion.body_key, suggestion.params) }}
        </div>
        <div class="k-mentor-actions mentor-actions">
          <q-btn
            flat
            dense
            no-caps
            icon="arrow_forward"
            class="k-btn-ink"
            :label="translated(suggestion.cta_key, suggestion.params)"
            v-bind="linkTo(suggestion.cta_url)"
          />
          <q-btn
            flat
            dense
            no-caps
            class="k-btn-outline"
            :label="t('wizard.mentor_dismiss')"
            :disable="dismissing"
            @click="$emit('dismiss', suggestion.key)"
          >
            <q-tooltip>{{ t('wizard.mentor_dismiss_tooltip') }}</q-tooltip>
          </q-btn>
        </div>
      </template>
    </div>
  </section>
</template>

<style scoped>
.mentor {
  display: flex;
  align-items: flex-start;
  gap: 20px;
  border-radius: 12px;
}
.mentor-icon {
  flex: none;
  margin-top: 2px;
}
.mentor-body {
  flex: 1;
  min-width: 0;
}
.mentor-quiet {
  display: flex;
  align-items: center;
  gap: 8px;
}
.mentor-title,
.mentor-text {
  margin-top: 6px;
}
.mentor-text {
  max-width: 660px;
}
.mentor-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
}
</style>
