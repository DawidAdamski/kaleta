// SPDX-License-Identifier: AGPL-3.0-or-later
import { onMounted, ref, shallowRef } from 'vue';

interface Answer<Value> {
  readonly data?: Value | undefined;
}

/**
 * An answer of the API, read when the screen opens and again with `reload`.
 *
 * `value` is `null` until the first answer. A later failure keeps what is
 * shown; its toast has been shown by then (`reportFailure`). Of two reads at the
 * same time only the later one counts.
 */
export function useAnswer<Value>(read: () => Promise<Answer<Value>>) {
  const value = shallowRef<Value | null>(null);
  const failed = ref(false);

  let latest = 0;

  async function reload(): Promise<void> {
    latest += 1;
    const mine = latest;
    const { data } = await read();
    if (mine !== latest) return;
    if (data !== undefined) value.value = data;
    failed.value = data === undefined;
  }

  onMounted(reload);
  return { value, failed, reload };
}

/** `useAnswer` for a list: `items` is `null` until the first answer. */
export function useList<Item>(read: () => Promise<Answer<readonly Item[]>>) {
  const { value: items, failed, reload } = useAnswer(read);
  return { items, failed, reload };
}
