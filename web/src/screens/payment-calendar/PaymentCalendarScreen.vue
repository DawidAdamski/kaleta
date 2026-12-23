<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Payment Calendar (artboard `3c`): a month of unposted planned occurrences and
 * projected subscription charges, its totals, what is already late, and the picked
 * day beside it. Every figure and every flag is the API's (`GET /payment-calendar/month`).
 */
import { Notify } from 'quasar';
import { computed, nextTick, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import IconButton from '../../components/IconButton.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { signedFiguresText } from '../../money';
import AppLink from '../../shell/AppLink.vue';
import { useSessionStore } from '../../stores/session';
import CalendarCell from './CalendarCell.vue';
import { monthText, plainText, shortDate, WEEKDAYS } from './calendarText';
import DayPanel from './DayPanel.vue';
import LinkDialog from './LinkDialog.vue';
import OverdueStrip from './OverdueStrip.vue';
import QuickAddDialog from './QuickAddDialog.vue';

type Month = components['schemas']['CalendarMonthResponse'];
type MonthRef = components['schemas']['CalendarMonthRef'];
type Occurrence = components['schemas']['CalendarOccurrence'];
type Skip = components['schemas']['CalendarSkip'];

const overdue_days = useSessionStore().current().payment_calendar_overdue_days;

// ── The month ───────────────────────────────────────────────────────────────
/** The month asked for; `null` is the month of the server's today. */
let wanted: MonthRef | null = null;
/** Which day to pick once the month is in: today's, the first, or the one picked. */
let pick: 'today' | 'first' | 'kept' = 'today';
const month = shallowRef<Month | null>(null);
const failed = ref(false);
let latest = 0;

async function load(): Promise<void> {
  latest += 1;
  const mine = latest;
  const { data } = await api.GET('/api/v1/payment-calendar/month', {
    params: { query: { ...(wanted ?? {}), overdue_days } },
  });
  if (mine !== latest) return;
  failed.value = data === undefined;
  if (data === undefined) return;
  month.value = data;
  if (pick === 'today') selected.value = data.today;
  else if (pick === 'first') selected.value = data.days[0]?.date ?? null;
  pick = 'kept';
}

function show(to: MonthRef | null, then: 'today' | 'first'): void {
  wanted = to;
  pick = then;
  void load();
}

// ── The picked day ──────────────────────────────────────────────────────────
const selected = ref<string | null>(null);
const panelOpen = ref(true);
const day = computed(() => month.value?.days.find((one) => one.date === selected.value) ?? null);

function openDay(date: string): void {
  selected.value = date;
  panelOpen.value = true;
}

/** Closing hides the button the keyboard was on: the focus goes back to the day. */
async function closeDay(): Promise<void> {
  panelOpen.value = false;
  await nextTick();
  document.querySelector<HTMLElement>(`[data-day="${selected.value}"]`)?.focus();
}

// ── What the quick add offers ────────────────────────────────────────────────
const accounts = useAnswer(() => api.GET('/api/v1/accounts/'));
const categories = useAnswer(() => api.GET('/api/v1/categories/options'));

void load();

// ── Writes ──────────────────────────────────────────────────────────────────
/** One write at a time: a double click must not post twice. */
const busy = ref(false);

async function write(run: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await run();
  } finally {
    busy.value = false;
  }
  await load();
}

function post(items: readonly Occurrence[], one: boolean): Promise<void> {
  return write(async () => {
    const { data } = await api.POST('/api/v1/payment-calendar/post', {
      body: {
        occurrences: items.map((item) => ({ planned_id: item.planned_id, date: item.date })),
      },
    });
    if (data === undefined || data.posted === 0) return;
    const message = one
      ? t('payment_calendar.posted', { name: items[0]?.name ?? '' })
      : t('payment_calendar.posted_all', { count: data.posted });
    Notify.create({ type: 'positive', message });
  });
}

function postAllDue(): Promise<void> {
  return write(async () => {
    const { data } = await api.POST('/api/v1/payment-calendar/post-due', {
      body: { lookback_days: overdue_days },
    });
    if (data === undefined) return;
    Notify.create(
      data.posted
        ? { type: 'positive', message: t('payment_calendar.posted_all', { count: data.posted }) }
        : { type: 'info', message: t('payment_calendar.posted_none') },
    );
  });
}

function skipPath(item: Occurrence | Skip) {
  return { params: { path: { pt_id: item.planned_id, occurrence_date: item.date } } };
}

function skip(item: Occurrence): Promise<void> {
  return write(async () => {
    const path = '/api/v1/planned-transactions/{pt_id}/occurrences/{occurrence_date}/skip';
    const { response } = await api.POST(path, skipPath(item));
    if (!response.ok) return;
    const params = { name: item.name, date: shortDate(item.date) };
    Notify.create({ type: 'info', message: t('payment_calendar.skipped_one', params) });
  });
}

function unskip(item: Skip): Promise<void> {
  return write(async () => {
    const path = '/api/v1/planned-transactions/{pt_id}/occurrences/{occurrence_date}/skip';
    const { response } = await api.DELETE(path, skipPath(item));
    if (!response.ok) return;
    const params = { name: item.name, date: shortDate(item.date) };
    Notify.create({ type: 'info', message: t('payment_calendar.unskipped', params) });
  });
}

const linking = shallowRef<Occurrence | null>(null);
const linkOpen = ref(false);
function link(item: Occurrence): void {
  linking.value = item;
  linkOpen.value = true;
}

const addOpen = ref(false);
function add(): void {
  addOpen.value = true;
}
</script>

<template>
  <div class="cal-screen">
    <div class="k-cal-head cal-head">
      <div class="cal-title-block">
        <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>
          {{ t('payment_calendar.eyebrow') }}
        </div>
        <div class="cal-title">
          <icon-button
            icon="chevron_left"
            size="12.83px"
            class="k-ink-2 cal-chevron"
            :name="t('payment_calendar.prev_month')"
            @click="month && show(month.previous, 'first')"
          />
          <h2 class="k-page-title spa-text-title">
            {{ month ? monthText(month.year, month.month) : '' }}
          </h2>
          <icon-button
            icon="chevron_right"
            size="12.83px"
            class="k-ink-2 cal-chevron"
            :name="t('payment_calendar.next_month')"
            @click="month && show(month.next, 'first')"
          />
        </div>
      </div>
      <div class="cal-actions">
        <q-btn
          flat
          no-caps
          dense
          class="k-title-action"
          icon="today"
          :label="t('payment_calendar.today')"
          @click="show(null, 'today')"
        />
        <app-link path="/planned" class="cal-link">
          <q-btn
            flat
            no-caps
            dense
            tabindex="-1"
            class="k-title-action"
            icon="list"
            :label="t('payment_calendar.list_view')"
          />
        </app-link>
        <q-btn
          flat
          no-caps
          dense
          class="k-title-action k-title-action--ink"
          icon="publish"
          :label="t('payment_calendar.post_all_due')"
          @click="postAllDue"
        />
      </div>
    </div>

    <load-failed v-if="month === null && failed" @retry="load" />
    <template v-else-if="month !== null">
      <div class="cal-kpis">
        <div class="k-stat-card k-stat-card--sm">
          <div class="k-eyebrow">{{ t('payment_calendar.month_in') }}</div>
          <div class="k-stat-figure k-stat-figure--sm" data-kpi="in">
            <span class="k-amount--in">+{{ plainText(month.total_in) }}</span>
          </div>
        </div>
        <div class="k-stat-card k-stat-card--sm">
          <div class="k-eyebrow">{{ t('payment_calendar.month_out') }}</div>
          <div class="k-stat-figure k-stat-figure--sm" data-kpi="out">
            <span class="k-amount--out">-{{ plainText(month.total_out) }}</span>
          </div>
        </div>
        <div class="k-stat-card k-stat-card--sm">
          <div class="k-eyebrow">{{ t('payment_calendar.month_net') }}</div>
          <div class="k-stat-figure k-stat-figure--sm" data-kpi="net">
            {{ signedFiguresText(month.total_net) }}
          </div>
        </div>
        <div class="k-stat-card k-stat-card--warm k-stat-card--sm">
          <div class="k-eyebrow k-warm-accent">{{ t('payment_calendar.overdue_count') }}</div>
          <div class="cal-overdue-figure">
            <span class="k-stat-figure k-stat-figure--sm k-warm-accent" data-kpi="overdue">
              {{ month.overdue.length }}
            </span>
            <span class="k-warm-accent spa-text-small">
              {{ t('payment_calendar.overdue_hint') }}
            </span>
          </div>
        </div>
      </div>

      <overdue-strip
        v-if="month.overdue.length"
        :items="month.overdue"
        :busy="busy"
        @post="post(month.overdue, false)"
        @link="link"
        @skip="skip"
      />

      <div class="cal-body">
        <section class="k-surface cal-grid-card">
          <div class="cal-grid cal-weekdays">
            <span v-for="key in WEEKDAYS" :key="key" class="k-cal-weekday">{{ t(key) }}</span>
          </div>
          <div class="cal-grid">
            <span
              v-for="blank in month.leading_blanks"
              :key="`lead-${blank}`"
              class="k-cal-day--blank cal-blank"
            />
            <calendar-cell
              v-for="one in month.days"
              :key="one.date"
              :day="one"
              :selected="one.date === selected"
              @open="openDay(one.date)"
            />
            <span
              v-for="blank in month.trailing_blanks"
              :key="`trail-${blank}`"
              class="k-cal-day--blank cal-blank"
            />
          </div>
        </section>
        <day-panel
          v-if="panelOpen && day !== null"
          :day="day"
          @close="closeDay"
          @add="add"
          @post="(item) => post([item], true)"
          @post-day="(items) => post(items, false)"
          @link="link"
          @skip="skip"
          @unskip="unskip"
        />
      </div>
    </template>
  </div>

  <link-dialog v-model="linkOpen" :occurrence="linking" @changed="load" />
  <quick-add-dialog
    v-if="day !== null"
    v-model="addOpen"
    :date="day.date"
    :accounts="accounts.value.value ?? []"
    :categories="categories.value.value ?? []"
    @changed="load"
  />
</template>

<style scoped>
.cal-screen {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.cal-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.cal-title-block {
  min-width: 0;
}
.cal-title {
  display: flex;
  align-items: center;
  gap: 14px;
}
/* `3c` draws bare 22px chevrons 14px from the title. The button is sized so its glyph
   is 22px (1.715em) and pulls its round box in by the rest, so it takes no more room
   than the glyph while the whole box stays clickable. */
.cal-chevron {
  margin: -4.4px;
}
.cal-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
}
.cal-link {
  display: inline-flex;
  text-decoration: none;
}
.cal-kpis {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 18px;
}
.cal-overdue-figure {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.cal-overdue-figure .k-stat-figure {
  margin-top: 5px;
}
.cal-body {
  display: flex;
  align-items: flex-start;
  gap: 20px;
}
.cal-grid-card {
  flex: 1;
  min-width: 0;
  padding: 20px;
  border-radius: 12px;
}
.cal-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 8px;
}
.cal-weekdays {
  margin-bottom: 10px;
  text-align: center;
}
.cal-blank {
  min-height: 102px;
}
@media (max-width: 767.98px) {
  .cal-kpis > * {
    flex: 1 1 calc(50% - 9px);
  }
  .cal-body {
    flex-direction: column;
    align-items: stretch;
  }
  .cal-grid-card {
    padding: 12px;
  }
  .cal-grid {
    gap: 4px;
  }
  .cal-blank {
    min-height: 56px;
  }
}
</style>

<style>
/* The calendar takes the wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.cal-screen) {
  max-width: 96rem;
}
</style>
