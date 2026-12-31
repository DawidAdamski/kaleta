// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineStore } from 'pinia';
import { ref } from 'vue';

const MAX_EVENT_IDS = 20;

/** What the parts of the shell share: which of its overlays is open, and past errors. */
export const useShellStore = defineStore('shell', () => {
  const drawerOpen = ref(false);
  const drawerMini = ref(false);
  const paletteOpen = ref(false);
  const shortcutsOpen = ref(false);
  const reportOpen = ref(false);
  /** The error events this page has seen, offered to a problem report. */
  const eventIds = ref<string[]>([]);

  /** Counts the reports filed from this page, so a list of them knows to reload. */
  const reportsFiled = ref(0);

  function reportFiled(): void {
    reportsFiled.value += 1;
  }

  function rememberEvent(eventId: string): void {
    if (eventIds.value.includes(eventId)) return;
    eventIds.value = [...eventIds.value, eventId].slice(-MAX_EVENT_IDS);
  }

  return {
    drawerOpen,
    drawerMini,
    paletteOpen,
    shortcutsOpen,
    reportOpen,
    eventIds,
    rememberEvent,
    reportsFiled,
    reportFiled,
  };
});
