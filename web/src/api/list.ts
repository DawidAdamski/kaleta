// SPDX-License-Identifier: AGPL-3.0-or-later
import { onMounted, ref, shallowRef } from 'vue';

interface Answer<Item> {
  readonly data?: readonly Item[] | undefined;
}

/**
 * A list from the API, read when the screen opens and again with `reload`.
 *
 * `items` is `null` until the first answer. A later failure keeps what is
 * shown; its toast has been shown by then (`reportFailure`).
 */
export function useList<Item>(read: () => Promise<Answer<Item>>) {
  const items = shallowRef<readonly Item[] | null>(null);
  const failed = ref(false);

  async function reload(): Promise<void> {
    const { data } = await read();
    if (data !== undefined) items.value = data;
    failed.value = data === undefined;
  }

  onMounted(reload);
  return { items, failed, reload };
}
