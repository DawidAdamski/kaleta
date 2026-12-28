<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The gift grid: people down the side, occasions across, one grid per year
 * (KAL-GFT-001 to 008). Every total comes from the API: a cell's save answers
 * with the year's grid, through one queue (`queue.ts`).
 *
 * The year is in the address (`?year=2042`); without it the server's current
 * year is shown. A family that never had an occasion gets the defaults, in its
 * language, by an explicit write the first time the page sees it.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../api/client';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import IconButton from '../../components/IconButton.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figuresText } from '../../money';
import GiftBoughtDialog, { type BuyableList } from './GiftBoughtDialog.vue';
import GiftCell from './GiftCell.vue';
import GiftLane from './GiftLane.vue';
import GiftNameDialog, { type LaneTarget } from './GiftNameDialog.vue';
import GiftNoteDialog, { type CellTarget } from './GiftNoteDialog.vue';
import { writeQueue } from './queue';

type Grid = components['schemas']['GiftGrid'];
type Cell = components['schemas']['GiftCellResponse'];
type Lane = components['schemas']['GiftLaneResponse'];
type Lanes = LaneTarget['lanes'];

const route = useRoute();
const router = useRouter();
/** The year asked for in the address; the server says which year that is when none is. */
const wanted = computed(() => {
  const year = Number(route.query.year);
  return Number.isInteger(year) && year > 0 ? year : undefined;
});

const grid = shallowRef<Grid | null>(null);
const failed = ref(false);
let read = 0;
let starting = false;

async function load(): Promise<void> {
  read += 1;
  const mine = read;
  const { data } = await api.GET('/api/v1/gifts/grid', {
    params: { query: wanted.value === undefined ? {} : { year: wanted.value } },
  });
  if (mine !== read) return;
  failed.value = data === undefined;
  if (data === undefined) return;
  if (!data.started && !starting) {
    starting = true;
    const { data: started } = await api.POST('/api/v1/gifts/occasions/defaults');
    if (started !== undefined) {
      await load();
      return;
    }
  }
  grid.value = data;
}
watch(wanted, load, { immediate: true });

const enqueue = writeQueue((answer) => {
  if (answer.year === grid.value?.year) grid.value = answer;
}, load);

function goTo(year: number | null | undefined): void {
  if (year === null || year === undefined) return;
  void router.push({ query: { ...route.query, year: String(year) } });
}

const cells = computed(() => {
  const byLanes = new Map<string, Cell>();
  for (const cell of grid.value?.cells ?? []) {
    byLanes.set(`${cell.person_id}-${cell.occasion_id}`, cell);
  }
  return byLanes;
});

function cellAt(person: Lane, occasion: Lane): Cell | null {
  return cells.value.get(`${person.id}-${occasion.id}`) ?? null;
}

// ── Adding people and occasions ────────────────────────────────────────────
const newPerson = ref('');
const newOccasion = ref('');
const addingPerson = ref(false);
const addingOccasion = ref(false);
const personErrors = useFieldErrors(['name'], addingPerson);
const occasionErrors = useFieldErrors(['name'], addingOccasion);

async function add(lanes: Lanes): Promise<void> {
  const people = lanes === 'people';
  const busy = people ? addingPerson : addingOccasion;
  if (busy.value) return;
  busy.value = true;
  (people ? personErrors : occasionErrors).clear();
  const { data } = await api.POST('/api/v1/gifts/{lanes}', {
    params: { path: { lanes } },
    body: { name: people ? newPerson.value : newOccasion.value },
  });
  busy.value = false;
  if (data === undefined) return;
  if (people) newPerson.value = '';
  else newOccasion.value = '';
  await load();
}

// ── A lane's menu ──────────────────────────────────────────────────────────
const renaming = shallowRef<LaneTarget | null>(null);
const renameOpen = ref(false);

function rename(lanes: Lanes, lane: Lane): void {
  renaming.value = { lanes, lane };
  renameOpen.value = true;
}

async function move(lanes: Lanes, lane: Lane, step: -1 | 1): Promise<void> {
  await api.POST('/api/v1/gifts/{lanes}/{lane_id}/move', {
    params: { path: { lanes, lane_id: lane.id } },
    body: { step },
  });
  await load();
}

interface Removal {
  readonly lanes: Lanes;
  readonly lane: Lane;
  readonly fromYear: number;
  readonly total: string;
  readonly takesOff: boolean;
}
const removal = shallowRef<Removal | null>(null);
const removeOpen = ref(false);

async function askToRemove(lanes: Lanes, lane: Lane): Promise<void> {
  const { data, response } = await api.GET('/api/v1/gifts/{lanes}/{lane_id}/removal', {
    params: { path: { lanes, lane_id: lane.id } },
  });
  if (data === undefined) {
    if (response.status === 404) await load();
    return;
  }
  removal.value = {
    lanes,
    lane,
    fromYear: data.from_year,
    total: data.total,
    takesOff: data.takes_off,
  };
  removeOpen.value = true;
}

async function remove(): Promise<void> {
  const asked = removal.value;
  if (asked === null) return;
  await api.POST('/api/v1/gifts/{lanes}/{lane_id}/archive', {
    params: { path: { lanes: asked.lanes, lane_id: asked.lane.id } },
    body: { from_year: asked.fromYear },
  });
  await load();
}

// ── A cell's menu ──────────────────────────────────────────────────────────
const target = shallowRef<CellTarget | null>(null);
const noteOpen = ref(false);
const boughtOpen = ref(false);
const firstBuyable = shallowRef<BuyableList | null>(null);

function aimAt(person: Lane, occasion: Lane): CellTarget | null {
  const cell = cellAt(person, occasion);
  if (cell === null) {
    Notify.create({ type: 'warning', message: t('gifts.cell_empty') });
    return null;
  }
  return { cell, person: person.name, occasion: occasion.name };
}

function openNote(person: Lane, occasion: Lane): void {
  target.value = aimAt(person, occasion);
  noteOpen.value = target.value !== null;
}

async function openBought(person: Lane, occasion: Lane): Promise<void> {
  const aimed = aimAt(person, occasion);
  if (aimed === null) return;
  const { data } = await api.GET('/api/v1/gifts/buyable');
  if (data === undefined) return;
  if (data.items.length === 0) {
    Notify.create({ type: 'warning', message: t('gifts.bought_no_tx') });
    return;
  }
  target.value = aimed;
  firstBuyable.value = data;
  boughtOpen.value = true;
}

async function notBought(person: Lane, occasion: Lane): Promise<void> {
  const cell = cellAt(person, occasion);
  if (cell === null) return;
  await enqueue(async () => {
    const { data } = await api.DELETE('/api/v1/gifts/cells/{cell_id}/bought', {
      params: { path: { cell_id: cell.id } },
    });
    if (data !== undefined)
      Notify.create({ type: 'positive', message: t('gifts.not_bought_done') });
    return data;
  });
}

/** A dialog saved: its answer is the grid; `null` when the gift was gone. */
function changed(answer: Grid | null): void {
  if (answer === null) void load();
  else void enqueue(() => Promise.resolve(answer));
}

// ── Copying the year before ────────────────────────────────────────────────
const copying = ref(false);
async function copyPrevious(): Promise<void> {
  const shown = grid.value;
  if (shown === null || copying.value) return;
  copying.value = true;
  const { data } = await api.POST('/api/v1/gifts/years/{year}/copy-previous', {
    params: { path: { year: shown.year } },
  });
  copying.value = false;
  if (data !== undefined) {
    Notify.create({
      type: 'positive',
      message: t('gifts.copied', { count: data.copied, year: data.from_year }),
    });
  }
  await load();
}
</script>

<template>
  <page-title :title="t('gifts.title')" :subtitle="t('gifts.subtitle')" />
  <load-failed v-if="grid === null && failed" @retry="load" />
  <template v-else-if="grid !== null">
    <div class="gifts-year">
      <div class="gifts-switcher">
        <icon-button
          icon="chevron_left"
          :name="t('gifts.previous_year')"
          :tooltip="false"
          class="k-accent-text"
          :disable="grid.previous_year === null"
          @click="goTo(grid.previous_year)"
        />
        <span class="spa-text-heading spa-strong">{{ grid.year }}</span>
        <icon-button
          icon="chevron_right"
          :name="t('gifts.next_year')"
          :tooltip="false"
          class="k-accent-text"
          :disable="grid.next_year === null"
          @click="goTo(grid.next_year)"
        />
      </div>
      <div class="gifts-total">
        <span class="spa-text-small k-muted">{{
          t('gifts.yearly_total', { year: grid.year })
        }}</span>
        <span class="spa-text-heading spa-strong k-mono" data-testid="gift-total">
          {{ figuresText(grid.total) }}
        </span>
      </div>
    </div>

    <div class="gifts-toolbar">
      <form class="gifts-add" novalidate @submit.prevent="add('people')">
        <q-input
          v-model="newPerson"
          :label="t('gifts.new_person')"
          dense
          outlined
          maxlength="100"
          class="gifts-add-field"
          v-bind="personErrors.errorProps('name')"
          @update:model-value="personErrors.clear()"
        />
        <q-btn
          type="submit"
          unelevated
          no-caps
          color="primary"
          icon="add"
          :label="t('gifts.add_person')"
          :loading="addingPerson"
        />
      </form>
      <form class="gifts-add" novalidate @submit.prevent="add('occasions')">
        <q-input
          v-model="newOccasion"
          :label="t('gifts.new_occasion')"
          dense
          outlined
          maxlength="100"
          class="gifts-add-field"
          v-bind="occasionErrors.errorProps('name')"
          @update:model-value="occasionErrors.clear()"
        />
        <q-btn
          type="submit"
          unelevated
          no-caps
          color="primary"
          icon="add"
          :label="t('gifts.add_occasion')"
          :loading="addingOccasion"
        />
      </form>
    </div>

    <div
      v-if="grid.copy_from_year !== null && grid.copy_from_year !== undefined"
      class="gifts-copy"
    >
      <span class="spa-text-body k-muted">{{ t('gifts.empty_year', { year: grid.year }) }}</span>
      <q-btn
        flat
        no-caps
        color="primary"
        icon="content_copy"
        :label="t('gifts.copy_from', { year: grid.copy_from_year })"
        :loading="copying"
        @click="copyPrevious"
      />
    </div>
    <div v-if="grid.people.length === 0" class="spa-text-body k-muted">
      {{ t('gifts.empty_people') }}
    </div>

    <div class="gifts-card k-surface">
      <div class="gifts-scroll">
        <table class="gifts-grid spa-text-body">
          <thead>
            <tr class="k-muted-strong">
              <th class="gifts-person spa-strong">{{ t('gifts.person_col') }}</th>
              <th v-for="(occasion, index) in grid.occasions" :key="occasion.id" class="spa-strong">
                <gift-lane
                  :lane="occasion"
                  column
                  :first="index === 0"
                  :last="index === grid.occasions.length - 1"
                  @rename="rename('occasions', occasion)"
                  @move="(step) => move('occasions', occasion, step)"
                  @remove="askToRemove('occasions', occasion)"
                />
              </th>
              <th class="gifts-total-col spa-strong">{{ t('gifts.total_col') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(person, index) in grid.people"
              :key="person.id"
              :data-testid="`gift-row-${person.id}`"
            >
              <th scope="row" class="gifts-person spa-strong">
                <gift-lane
                  :lane="person"
                  :column="false"
                  :first="index === 0"
                  :last="index === grid.people.length - 1"
                  @rename="rename('people', person)"
                  @move="(step) => move('people', person, step)"
                  @remove="askToRemove('people', person)"
                />
              </th>
              <td v-for="occasion in grid.occasions" :key="occasion.id" class="gifts-cell">
                <gift-cell
                  :year="grid.year"
                  :person-id="person.id"
                  :occasion-id="occasion.id"
                  :person="person.name"
                  :occasion="occasion.name"
                  :cell="cellAt(person, occasion)"
                  :enqueue="enqueue"
                  @note="openNote(person, occasion)"
                  @bought="openBought(person, occasion)"
                  @not-bought="notBought(person, occasion)"
                />
              </td>
              <td
                class="gifts-total-col spa-strong k-mono"
                :data-testid="`gift-row-total-${person.id}`"
              >
                {{ figuresText(grid.row_totals[person.id] ?? '0') }}
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" class="gifts-person spa-strong">{{ t('gifts.total_col') }}</th>
              <td
                v-for="occasion in grid.occasions"
                :key="occasion.id"
                class="spa-strong k-mono"
                :data-testid="`gift-col-total-${occasion.id}`"
              >
                {{ figuresText(grid.column_totals[occasion.id] ?? '0') }}
              </td>
              <td class="gifts-total-col spa-strong k-mono" data-testid="gift-grid-total">
                {{ figuresText(grid.total) }}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </template>

  <gift-name-dialog v-model="renameOpen" :target="renaming" @changed="load" />
  <gift-note-dialog v-model="noteOpen" :target="target" @changed="changed" />
  <gift-bought-dialog
    v-model="boughtOpen"
    :target="target"
    :first="firstBuyable"
    @changed="changed"
  />
  <confirm-dialog
    v-model="removeOpen"
    :title="t('gifts.archive_title', { name: removal?.lane.name ?? '' })"
    :question="
      t('gifts.archive_body', { name: removal?.lane.name ?? '', year: removal?.fromYear ?? '' })
    "
    :action="{ label: t('gifts.archive_confirm'), icon: 'delete' }"
    @confirm="remove"
  >
    <div v-if="removal?.takesOff" class="spa-text-body k-muted" data-testid="gift-archive-removes">
      {{ t('gifts.archive_removes', { amount: figuresText(removal.total) }) }}
    </div>
  </confirm-dialog>
</template>

<style scoped>
.gifts-year {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
  margin-top: 8px;
}
.gifts-switcher {
  display: flex;
  align-items: center;
  gap: 4px;
}
.gifts-total {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
.gifts-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 12px;
  margin-top: 8px;
}
.gifts-add {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 12px;
}
.gifts-add-field {
  width: 192px;
}
.gifts-copy {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 8px;
}
.gifts-card {
  margin-top: 8px;
  border-radius: 12px;
  overflow: hidden;
}
.gifts-scroll {
  width: 100%;
  overflow-x: auto;
  padding: 0 20px 8px;
}
.gifts-grid {
  border-collapse: separate;
  border-spacing: 0;
  min-width: 100%;
}
.gifts-grid th,
.gifts-grid td {
  padding: 4px 8px;
  border-bottom: 1px solid var(--k-hairline);
  white-space: nowrap;
  text-align: right;
}
.gifts-grid thead th {
  padding-top: 16px;
}
.gifts-grid .gifts-person {
  position: sticky;
  left: 0;
  z-index: 1;
  text-align: left;
  background: var(--k-surface);
}
.gifts-grid .gifts-cell {
  min-width: 7.5rem;
}
</style>
