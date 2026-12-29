// SPDX-License-Identifier: AGPL-3.0-or-later
import { onScopeDispose, readonly, ref, type Ref } from 'vue';

/** Below this width the dashboard is the phone's bands (artboard `1f`), above it the grid. */
const PHONE = '(max-width: 767.98px)';

/**
 * Whether the dashboard is drawn for a phone: the same line as the theme's
 * `.k-dash-card`. It follows the window, where the NiceGUI page decided once.
 */
export function useNarrow(): Readonly<Ref<boolean>> {
  const query = window.matchMedia(PHONE);
  const narrow = ref(query.matches);
  const follow = (event: MediaQueryListEvent): void => {
    narrow.value = event.matches;
  };
  query.addEventListener('change', follow);
  onScopeDispose(() => query.removeEventListener('change', follow));
  return readonly(narrow);
}
