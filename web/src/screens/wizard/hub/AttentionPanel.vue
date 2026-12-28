<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What the dashboard's "Needs attention" banner lists, here with the reason for each
 * and the way to it. Several of one kind are one row that opens to their names
 * (KAL-WAC-006, KAL-WAC-007). The grouping is the API's.
 */
import { ref } from 'vue';
import type { components } from '../../../generated/api';
import { t, translated, type MessageKey } from '../../../i18n';
import AppLink from '../../../shell/AppLink.vue';

type Section = components['schemas']['AttentionSection'];
type Severity = components['schemas']['ActionSeverity'];

defineProps<{ sections: readonly Section[] }>();

const ICON: Readonly<Record<Severity, string>> = {
  danger: 'error',
  warning: 'warning',
  info: 'info',
};
const TONE: Readonly<Record<Severity, string>> = {
  danger: 'k-trend--neg',
  warning: 'k-trend--warn',
  info: 'k-muted',
};

const open = ref(new Set<string>());
function toggle(id: string): void {
  const next = new Set(open.value);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  open.value = next;
}

function sectionName(section: Section['section']): string {
  return t(`wizard.attention_section_${section}` as MessageKey);
}
</script>

<template>
  <section id="attention" class="attention" data-testid="wizard-attention">
    <div class="k-section-rule">
      <span class="k-section-rule-title" role="heading" aria-level="3">{{
        t('wizard.attention_title')
      }}</span>
    </div>
    <div v-for="section in sections" :key="section.section" class="attention-section">
      <div class="k-eyebrow attention-section-name">{{ sectionName(section.section) }}</div>
      <div
        v-for="(row, index) in section.rows"
        :key="`${section.section}-${index}`"
        class="attention-row k-attention-row"
        :data-action-kind="row.kind"
        :data-severity="row.severity"
      >
        <q-icon
          :name="ICON[row.severity]"
          size="20px"
          :class="['attention-icon', TONE[row.severity]]"
        />
        <div class="attention-text">
          <div class="k-ink spa-text-body spa-strong">
            {{ translated(row.title_key, row.params) }}
          </div>
          <div class="k-muted spa-text-small">{{ translated(row.body_key, row.params) }}</div>
          <ul
            v-if="row.entries.length && open.has(`${section.section}-${index}`)"
            class="attention-entries"
          >
            <li v-for="entry in row.entries" :key="entry.href">
              <app-link :path="entry.href" class="k-accent-text spa-text-small">
                {{ translated(entry.title_key, entry.params) }}
              </app-link>
            </li>
          </ul>
        </div>
        <q-btn
          v-if="row.entries.length"
          flat
          dense
          no-caps
          class="k-link-action attention-more"
          :label="
            open.has(`${section.section}-${index}`)
              ? t('wizard.attention_hide')
              : t('wizard.attention_show')
          "
          :aria-expanded="open.has(`${section.section}-${index}`) ? 'true' : 'false'"
          @click="toggle(`${section.section}-${index}`)"
        />
        <app-link :path="row.href" class="k-accent-text spa-text-small spa-strong attention-open">
          {{ t('wizard.open') }}
        </app-link>
      </div>
    </div>
  </section>
</template>

<style scoped>
.attention-section-name {
  margin-top: 16px;
}
.attention-more {
  /* On the same line box as the Open link beside it: no padding of its own. */
  padding: 0;
  min-height: 0;
}
.attention-row {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--k-hairline);
}
.attention-icon {
  flex: none;
}
.attention-text {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.attention-entries {
  margin: 6px 0 0;
  padding-left: 18px;
}
.attention-more,
.attention-open {
  flex: none;
}
.attention-open {
  text-decoration: none;
}
</style>
