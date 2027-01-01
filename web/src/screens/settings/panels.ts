// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The panel of each tab the SPA shows, by the tab's name: one line per tab.
 *
 * A tab is ported when `SETTINGS_PORTED_TABS` in `src/kaleta/spa.py` names it;
 * `tests/settings.test.ts` holds the two together. A tab without a panel here is a
 * link to NiceGUI's `/settings?tab=<name>`.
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
