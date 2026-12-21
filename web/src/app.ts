// SPDX-License-Identifier: AGPL-3.0-or-later
import { createPinia } from 'pinia';
import { Dark, Notify, Quasar } from 'quasar';
import { createApp, type App, type Component } from 'vue';
import type { Router } from 'vue-router';
import { connectApi } from './api/client';
import { ApiError, fetchSession, signInUrl, unlockUrl, type Session } from './api/session';
import BootError from './BootError.vue';
import { currentPath, leave, reload } from './browser';
import { brand } from './generated/shared';
import { loadLanguage } from './i18n';
import { reportFailure } from './report';
import AppShell from './shell/AppShell.vue';
import { useSessionStore } from './stores/session';
import { useShellStore } from './stores/shell';

/** Icon names are Material's, drawn outlined as on the artboards; one font serves them all. */
function materialOutlined(name: string): { cls: string; content: string } | undefined {
  return /^[a-z][a-z0-9_]*$/.test(name)
    ? { cls: 'material-icons-outlined', content: name }
    : undefined;
}

function build(root: Component, dark: boolean): App {
  return createApp(root).use(Quasar, {
    plugins: { Dark, Notify },
    config: { brand, dark, notify: { position: 'bottom', multiLine: true } },
    iconMapFn: materialOutlined,
  });
}

/** The session, or `null` once the browser is on its way to another page. */
async function openSession(): Promise<Session | null> {
  try {
    const session = await fetchSession();
    if (!session.locked) return session;
    leave(unlockUrl(currentPath()));
  } catch (error) {
    if (!(error instanceof ApiError) || error.failure.status !== 401) throw error;
    leave(signInUrl(currentPath()));
  }
  return null;
}

async function startShell(session: Session, router: Router): Promise<void> {
  await loadLanguage(session.language);
  const app = build(AppShell, session.darkMode).use(createPinia()).use(router);
  const store = useSessionStore();
  store.replace(session);
  useShellStore().drawerMini = session.sidebarMini;
  connectApi({
    current: store.current,
    replace: store.replace,
    report: reportFailure,
    path: currentPath,
    leave,
    reload,
  });
  await router.isReady();
  app.mount('#app');
}

/** Without a session there is no shell; the server put language and mode on the page. */
async function showBootError(): Promise<void> {
  await loadLanguage(document.documentElement.lang);
  build(BootError, document.body.classList.contains('body--dark')).mount('#app');
}

export async function start(router: Router): Promise<void> {
  try {
    const session = await openSession();
    if (session !== null) await startShell(session, router);
  } catch (error) {
    console.error(error);
    await showBootError();
  }
}
