// SPDX-License-Identifier: AGPL-3.0-or-later
import { createRouter, type Router, type RouterHistory, type RouteRecordRaw } from 'vue-router';
import type { MessageKey } from './i18n';
import type { Screen } from './screens';
import EmptyScreen from './shell/EmptyScreen.vue';

declare module 'vue-router' {
  interface RouteMeta {
    /** Set on every ported screen, and only there. */
    titleKey?: MessageKey;
  }
}

/** `/funds/{fund_id}`, as the server writes it, in the router's spelling. */
function routerPath(path: string): string {
  return path.replace(/\{(\w+)\}/g, ':$1');
}

export function createAppRouter(
  screens: Readonly<Record<string, Screen>>,
  history: RouterHistory,
): Router {
  const routes: RouteRecordRaw[] = Object.entries(screens).map(([path, screen]) => ({
    path: routerPath(path),
    component: screen.load,
    meta: { titleKey: screen.titleKey },
  }));
  routes.push({ path: '/:rest(.*)*', component: EmptyScreen });
  return createRouter({ history, routes });
}

/** Is there a screen for `path` here, or does the server have to answer it? */
export function isPorted(router: Router, path: string): boolean {
  return router.resolve(path).meta.titleKey !== undefined;
}
