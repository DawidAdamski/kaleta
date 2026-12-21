// SPDX-License-Identifier: AGPL-3.0-or-later
import { onBeforeUnmount, onMounted } from 'vue';
import { useShellStore } from '../stores/shell';
import { useOpenPage } from './navigation';

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && target.matches('input, textarea, select');
}

/** Browsers use Ctrl+K for their own search field, so this one is always taken from them. */
function isPaletteKey(event: KeyboardEvent): boolean {
  return (event.metaKey || event.ctrlKey) && !event.altKey && event.key.toLowerCase() === 'k';
}

/** Ctrl/Cmd+K, ? and Alt+N, on every page. */
export function useShortcuts(): void {
  const shell = useShellStore();
  const openPage = useOpenPage();

  function onPlainKey(event: KeyboardEvent): void {
    // The key's place, not its letter: Option+N types a tilde on a Mac.
    if (event.altKey && event.code === 'KeyN') void openPage('/transactions?new=1');
    else if (!event.altKey && event.key === '?') shell.shortcutsOpen = true;
  }

  function onKey(event: KeyboardEvent): void {
    if (isPaletteKey(event)) {
      event.preventDefault();
      shell.paletteOpen = true;
    } else if (!event.metaKey && !event.ctrlKey && !isTyping(event.target)) {
      onPlainKey(event);
    }
  }

  onMounted(() => {
    document.addEventListener('keydown', onKey, true);
  });
  onBeforeUnmount(() => {
    document.removeEventListener('keydown', onKey, true);
  });
}
