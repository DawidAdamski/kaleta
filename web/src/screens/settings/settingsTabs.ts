// SPDX-License-Identifier: AGPL-3.0-or-later
/** Which tab an address names, and the address of a tab. */
import { settingsTabs } from '../../generated/shared';

export type SettingsTab = (typeof settingsTabs)[number]['name'];

const FIRST: SettingsTab = settingsTabs[0].name;

/** The tab of `/settings/<asked>`: an unknown name opens the first, as `?tab=` did. */
export function settingsTabName(asked: unknown): SettingsTab {
  return settingsTabs.find((entry) => entry.name === asked)?.name ?? FIRST;
}

/** The page of a tab. */
export function settingsTabHref(tab: SettingsTab): string {
  return `/settings/${tab}`;
}
