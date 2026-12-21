// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { expect, test } from 'vitest';
import { defineComponent } from 'vue';
import { useList } from '../src/api/list';

test('an older answer that arrives late does not replace a newer one', async () => {
  const answers: ((answer: { data: string[] }) => void)[] = [];
  let list: ReturnType<typeof useList<string>> | undefined;
  const Screen = defineComponent({
    setup() {
      list = useList<string>(() => new Promise((resolve) => answers.push(resolve)));
      return () => null;
    },
  });
  const screen = mount(Screen);
  void list?.reload();
  answers[1]?.({ data: ['new'] });
  await flushPromises();
  answers[0]?.({ data: ['old'] });
  await flushPromises();
  expect(list?.items.value).toEqual(['new']);
  screen.unmount();
});
