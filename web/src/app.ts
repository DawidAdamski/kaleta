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
import { loadLanguage, quasarLanguage } from './i18n';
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

async function build(root: Component, language: string, dark: boolean): Promise<App> {
  const lang = await quasarLanguage(language);
  const app = createApp(root).use(Quasar, {
    plugins: { Dark, Notify },
    ...(lang === undefined ? {} : { lang }),
    config: {
      brand,
      dark,
      // The server writes the page's language on <html>; Quasar's English pack
      // would overwrite "en" with "en-US" (KAL-UIX-003).
      lang: { noHtmlAttrs: true },
      notify: { position: 'bottom', multiLine: true },
    },
  });
  app.config.globalProperties.$q.iconMapFn = materialOutlined;
  return app;
}

const SENT_TO_LOGIN = 'kaleta-sent-to-login';

/**
 * The session, or `null` once the browser is on its way to another page.
 *
 * The login page sends a signed-in browser straight back. The page guard and the
 * API can disagree about who that is (the API refuses a suspended family, the
 * guard does not look), so a second refusal in a row is an error, not one more trip.
 */
async function openSession(): Promise<Session | null> {
  try {
    const session = await fetchSession();
    sessionStorage.removeItem(SENT_TO_LOGIN);
    if (!session.locked) return session;
    leave(unlockUrl(currentPath()));
  } catch (error) {
    const signedOut = error instanceof ApiError && error.failure.status === 401;
    if (!signedOut || sessionStorage.getItem(SENT_TO_LOGIN) !== null) {
      sessionStorage.removeItem(SENT_TO_LOGIN);
      throw error;
    }
    sessionStorage.setItem(SENT_TO_LOGIN, 'yes');
    leave(signInUrl(currentPath()));
  }
  return null;
}

async function startShell(session: Session, router: Router): Promise<void> {
  await loadLanguage(session.language);
  const app = await build(AppShell, session.language, session.dark_mode);
  app.use(createPinia()).use(router);
  const store = useSessionStore();
  store.replace(session);
  useShellStore().drawerMini = session.sidebar_mini;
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
  const language = document.documentElement.lang;
  await loadLanguage(language);
  const app = await build(BootError, language, document.body.classList.contains('body--dark'));
  app.mount('#app');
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
