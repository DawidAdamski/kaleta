<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Marks a gift bought by linking the expense that paid for it (KAL-GFT-003).
 *
 * The list starts with the newest unlinked expenses; typing asks the server, which
 * finds older ones too, by description, amount or date. Of two searches typed one
 * after the other only the later answer is shown.
 */
import { Notify } from 'quasar';
import { ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figuresText } from '../../money';
import type { CellTarget } from './GiftNoteDialog.vue';

type Buyable = components['schemas']['GiftBuyable'];
export type BuyableList = components['schemas']['GiftBuyableList'];

const props = defineProps<{ target: CellTarget | null; first: BuyableList | null }>();
const emit = defineEmits<{ changed: [grid: components['schemas']['GiftGrid'] | null] }>();
const open = defineModel<boolean>({ required: true });

const picked = shallowRef<Buyable | null>(null);
const options = shallowRef<readonly Buyable[]>([]);
const more = ref(false);
const { clear, errorProps } = useFieldErrors(['transaction_id'], open);
const missing = ref(false);

function reset(): void {
  clear();
  missing.value = false;
  picked.value = null;
  options.value = props.first?.items ?? [];
  more.value = props.first?.more ?? false;
}

function label(item: Buyable): string {
  return `${item.date} · ${item.description || '—'} · ${figuresText(item.amount)}`;
}

let searched = 0;
async function search(
  text: string,
  update: (apply: () => void) => void,
  abort: () => void,
): Promise<void> {
  searched += 1;
  const mine = searched;
  const { data } = await api.GET('/api/v1/gifts/buyable', {
    params: { query: text.trim() === '' ? {} : { search: text.trim().slice(0, 100) } },
  });
  if (mine !== searched || data === undefined) {
    abort();
    return;
  }
  update(() => {
    options.value = data.items;
    more.value = data.more;
  });
}

async function save(): Promise<boolean> {
  const target = props.target;
  if (target === null) return false;
  clear();
  missing.value = picked.value === null;
  if (picked.value === null) return false;
  const { data, response } = await api.PUT('/api/v1/gifts/cells/{cell_id}/bought', {
    params: { path: { cell_id: target.cell.id } },
    body: { transaction_id: picked.value.id },
  });
  if (data !== undefined) {
    Notify.create({ type: 'positive', message: t('gifts.bought_done') });
    emit('changed', data);
    return true;
  }
  if (response.status === 404) emit('changed', null);
  return false;
}

function fieldProps() {
  const server = errorProps('transaction_id');
  if (server.error) return server;
  return missing.value
    ? { error: true as const, errorMessage: t('gifts.bought_pick_required') }
    : server;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('gifts.bought_title')"
    :save="save"
    :width="460"
    :action="{ label: t('gifts.bought_confirm'), icon: 'check' }"
    @reset="reset"
  >
    <div class="spa-text-body k-muted">{{ t('gifts.bought_body') }}</div>
    <q-select
      v-model="picked"
      :options="options"
      :option-label="label"
      option-value="id"
      :label="t('gifts.bought_pick')"
      :hint="more ? t('gifts.bought_more', { count: options.length }) : undefined"
      outlined
      dense
      use-input
      hide-selected
      fill-input
      input-debounce="250"
      v-bind="fieldProps()"
      @filter="search"
      @update:model-value="missing = false"
    >
      <template #no-option>
        <q-item>
          <q-item-section class="k-muted">{{ t('gifts.bought_none_found') }}</q-item-section>
        </q-item>
      </template>
    </q-select>
  </form-dialog>
</template>
