<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { t, type MessageKey } from '../i18n';
import { useShellStore } from '../stores/shell';

const shell = useShellStore();
const sections: readonly { title: MessageKey; keys: readonly (readonly [string, MessageKey])[] }[] =
  [
    {
      title: 'common.shortcuts_global',
      keys: [
        ['Alt+N', 'common.shortcut_new_tx'],
        ['?', 'common.shortcut_open_help'],
      ],
    },
    {
      title: 'common.shortcuts_transactions',
      keys: [
        ['Enter', 'common.shortcut_submit'],
        ['Ctrl/⌘+Enter', 'common.shortcut_submit_next'],
        ['Escape', 'common.shortcut_close'],
      ],
    },
  ];
</script>

<template>
  <q-dialog v-model="shell.shortcutsOpen">
    <q-card class="spa-dialog">
      <h2 class="spa-dialog-title">{{ t('common.shortcuts_help') }}</h2>
      <template v-for="section in sections" :key="section.title">
        <h3 class="k-eyebrow spa-section">{{ t(section.title) }}</h3>
        <dl class="spa-pairs">
          <template v-for="[keys, meaning] in section.keys" :key="keys">
            <dt class="k-mono k-ink">{{ keys }}</dt>
            <dd>{{ t(meaning) }}</dd>
          </template>
        </dl>
      </template>
      <div class="spa-row spa-end">
        <q-btn v-close-popup flat :label="t('common.close')" />
      </div>
    </q-card>
  </q-dialog>
</template>
