// SPDX-License-Identifier: AGPL-3.0-or-later
/** Which tab an address names, and where a tab lives while Settings has two halves. */
import { settingsTabs } from '../../generated/shared';
import { panels } from './panels';

export type SettingsTab = (typeof settingsTabs)[number]['name'];

const FIRST: SettingsTab = settingsTabs[0].name;

/** The tab of `/settings/<asked>`: an unknown name opens the first, as `?tab=` did. */
export function settingsTabName(asked: unknown): SettingsTab {
  return settingsTabs.find((entry) => entry.name === asked)?.name ?? FIRST;
}

/** The SPA's page of a ported tab, NiceGUI's of another. */
export function settingsTabHref(tab: SettingsTab): string {
  return tab in panels ? `/settings/${tab}` : `/settings?tab=${tab}`;
}
