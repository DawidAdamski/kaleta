<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One gift: what is planned for a person and an occasion, typed where it stands.
 *
 * The amount is saved when the member leaves the cell or presses Enter, not at
 * each key, and only when it changed. Emptying a cell deletes the gift with its
 * note, so it asks first (KAL-GFT-008); "Cancel" puts the amount back. The save
 * goes through the screen's queue (`enqueue`), which keeps the totals of the
 * last answer only.
 */
import { computed, ref, watch } from 'vue';
import { api } from '../../api/client';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { amountText, figuresText, readAmount, sameAmount } from '../../money';
import type { Enqueue } from './queue';

type Cell = components['schemas']['GiftCellResponse'];

const props = defineProps<{
  year: number;
  personId: number;
  occasionId: number;
  person: string;
  occasion: string;
  cell: Cell | null;
  enqueue: Enqueue;
}>();
const emit = defineEmits<{ note: []; bought: []; notBought: [] }>();

const shown = (): string => (props.cell === null ? '' : amountText(props.cell.amount));
const text = ref(shown());
const focused = ref(false);
/** What this cell last asked the server to hold: Enter and the blur after it save once. */
let asked = props.cell?.amount ?? '';

/** An answer from outside changes the cell, unless the member is typing in it. */
watch(
  () => props.cell?.amount ?? '',
  (now) => {
    asked = now;
    if (!focused.value) text.value = shown();
  },
);

const saving = ref(false);
const { clear: clearErrors, errorProps } = useFieldErrors(['amount'], saving);
const asking = ref(false);
/** Names that follow a rename: the cell stays, its person or occasion is renamed. */
const name = computed(() =>
  t('gifts.cell_label', { person: props.person, occasion: props.occasion }),
);

function path() {
  return {
    params: {
      path: { year: props.year, person_id: props.personId, occasion_id: props.occasionId },
    },
  };
}

function commit(): void {
  const typed = readAmount(text.value);
  if (typed === '') {
    if (asked === '') return;
    asking.value = true;
    return;
  }
  if (asked !== '' && sameAmount(typed, asked)) {
    text.value = amountText(asked);
    return;
  }
  asked = typed;
  props.enqueue(async () => {
    saving.value = true;
    clearErrors();
    const { data } = await api.PUT('/api/v1/gifts/years/{year}/cells/{person_id}/{occasion_id}', {
      ...path(),
      body: { amount: typed },
    });
    saving.value = false;
    // Refused: the next try is a new one, even with the same text.
    if (data === undefined) asked = props.cell?.amount ?? '';
    return data;
  });
}

function leave(): void {
  focused.value = false;
  commit();
}

function keep(): void {
  text.value = shown();
}

/** Asked and not confirmed: Cancel, Escape or a click beside it puts the amount back. */
watch(asking, (open) => {
  if (!open && asked !== '') keep();
});

function empty(): void {
  asked = '';
  props.enqueue(async () => {
    const { data } = await api.DELETE(
      '/api/v1/gifts/years/{year}/cells/{person_id}/{occasion_id}',
      path(),
    );
    return data;
  });
}

const options = computed(() =>
  t('gifts.cell_options', { person: props.person, occasion: props.occasion }),
);
</script>

<template>
  <div class="gift-cell">
    <q-input
      v-model="text"
      dense
      borderless
      hide-bottom-space
      inputmode="decimal"
      autocomplete="off"
      class="gift-amount"
      input-class="k-mono gift-amount-input"
      :aria-label="name"
      :data-testid="`gift-cell-${personId}-${occasionId}`"
      v-bind="errorProps('amount')"
      @focus="focused = true"
      @blur="leave"
      @keydown.enter="commit"
    >
      <q-tooltip v-if="cell?.note">{{ cell.note }}</q-tooltip>
    </q-input>
    <icon-button icon="more_vert" :name="options" :tooltip="false" size="xs" class="k-muted">
      <q-menu>
        <q-list dense>
          <q-item v-close-popup clickable @click="emit('note')">
            <q-item-section>{{ t('gifts.note') }}</q-item-section>
          </q-item>
          <q-item v-if="cell?.bought" v-close-popup clickable @click="emit('notBought')">
            <q-item-section>{{ t('gifts.mark_not_bought') }}</q-item-section>
          </q-item>
          <q-item v-else v-close-popup clickable @click="emit('bought')">
            <q-item-section>{{ t('gifts.mark_bought') }}</q-item-section>
          </q-item>
        </q-list>
      </q-menu>
    </icon-button>
  </div>
  <div
    v-if="cell?.bought && cell.actual_cost"
    class="gift-bought k-accent-text spa-text-small"
    :data-testid="`gift-bought-${cell.id}`"
  >
    {{ t('gifts.bought_cost', { amount: figuresText(cell.actual_cost) }) }}
  </div>
  <confirm-dialog
    v-model="asking"
    :question="t('gifts.empty_confirm', { person, occasion })"
    @confirm="empty"
  />
</template>

<style scoped>
.gift-cell {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: nowrap;
}
.gift-amount {
  width: 96px;
}
.gift-amount :deep(.gift-amount-input) {
  text-align: right;
}
.gift-bought {
  text-align: right;
  padding-right: 28px;
}
</style>
