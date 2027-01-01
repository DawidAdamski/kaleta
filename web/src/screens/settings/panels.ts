// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The panel of each tab, by the tab's name: one line per tab.
 *
 * The tabs are `SETTINGS_TABS` in `src/kaleta/spa.py`; `tests/settings.test.ts`
 * holds the two together.
 */
import type { Component } from 'vue';

export const panels: Readonly<Record<string, () => Promise<Component>>> = {
  general: () => import('./GeneralPanel.vue'),
  appearance: () => import('./AppearancePanel.vue'),
  features: () => import('./FeaturesPanel.vue'),
  import: () => import('./import/ImportPanel.vue'),
  history: () => import('./history/HistoryPanel.vue'),
  notifications: () => import('./notifications/NotificationsPanel.vue'),
  data: () => import('./data/DataPanel.vue'),
  privacy: () => import('./privacy/PrivacyPanel.vue'),
  security: () => import('./security/SecurityPanel.vue'),
  household: () => import('./household/HouseholdPanel.vue'),
  about: () => import('./about/AboutPanel.vue'),
};
