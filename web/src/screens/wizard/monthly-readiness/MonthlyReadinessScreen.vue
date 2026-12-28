<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Monthly Readiness: four stages for the server's current month. Every count, the
 * month and what can be copied come from `/monthly-readiness`; each button sends one
 * request and shows the page the API answers with.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef, watch } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { currentLanguage, t } from '../../../i18n';
import { figuresText } from '../../../money';
import { useLinkTo } from '../budget-builder/links';
import StageCard from './StageCard.vue';

type Page = components['schemas']['MonthlyReadinessPage'];

const answer = useAnswer(() => api.GET('/api/v1/monthly-readiness'));
const page = shallowRef<Page | null>(null);
watch(answer.value, (value) => {
  if (value !== null) page.value = value;
});
const linkTo = useLinkTo();
const busy = ref(false);

/** "December 2026", in the member's language. */
function monthName(year: number, month: number): string {
  const day = new Date(Date.UTC(year, month - 1, 1));
  return new Intl.DateTimeFormat(currentLanguage(), {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(day);
}

/** `14.12`, as the old list wrote a bill's day. */
function dayText(iso: string): string {
  const [, month, day] = iso.split('-');
  return `${day}.${month}`;
}

async function send(write: () => Promise<{ data?: Page }>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    const { data } = await write();
    if (data) page.value = data;
  } finally {
    busy.value = false;
  }
}

function mark(stage: 1 | 2 | 3 | 4, done: boolean): Promise<void> {
  return send(() =>
    api.PUT('/api/v1/monthly-readiness/stages/{stage}', {
      params: { path: { stage } },
      body: { done },
    }),
  );
}

function seen(plannedId: number, value: boolean): Promise<void> {
  return send(() =>
    api.PUT('/api/v1/monthly-readiness/bills/{planned_id}', {
      params: { path: { planned_id: plannedId } },
      body: { seen: value },
    }),
  );
}

async function copy(): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    const { data } = await api.POST('/api/v1/monthly-readiness/copy-budgets');
    if (!data) return;
    page.value = data.page;
    Notify.create({
      type: 'positive',
      message: t('monthly_readiness.stage_3_applied', { count: data.written }),
    });
  } finally {
    busy.value = false;
  }
}

const thisMonth = computed(() => (page.value ? monthName(page.value.year, page.value.month) : ''));
</script>

<template>
  <load-failed v-if="page === null && answer.failed.value" @retry="answer.reload" />
  <div v-else-if="page !== null" class="readiness">
    <page-title
      :title="t('monthly_readiness.title')"
      :subtitle="t('monthly_readiness.subtitle', { month: thisMonth })"
    >
      <q-badge
        :color="page.ready ? 'positive' : 'primary'"
        class="spa-text-cell readiness-badge"
        :label="t('monthly_readiness.progress', { done: page.done_count, total: 4 })"
      />
    </page-title>
    <p
      v-if="page.in_household"
      class="k-muted spa-text-body readiness-household"
      data-testid="readiness-household"
    >
      {{ t('monthly_readiness.household_shared') }}
    </p>

    <stage-card
      :number="1"
      title="monthly_readiness.stage_1_title"
      complete="monthly_readiness.stage_1_complete"
      :done="page.close.done"
      :busy="busy"
      @mark="(done) => mark(1, done)"
    >
      <p class="k-muted spa-text-body stage-text">
        {{
          t('monthly_readiness.stage_1_body', {
            month: monthName(page.close.last_year, page.close.last_month),
            count: page.close.uncategorised_count,
          })
        }}
      </p>
      <template #actions>
        <q-btn
          v-if="page.close.uncategorised_count > 0"
          flat
          size="sm"
          color="primary"
          icon="open_in_new"
          :label="t('monthly_readiness.stage_1_review')"
          v-bind="linkTo(page.close.review_href)"
        />
      </template>
    </stage-card>

    <stage-card
      :number="2"
      title="monthly_readiness.stage_2_title"
      complete="monthly_readiness.stage_2_complete"
      :done="page.income.done"
      :busy="busy"
      @mark="(done) => mark(2, done)"
    >
      <p v-if="!page.income.rows.length" class="k-muted spa-text-body stage-text">
        {{ t('monthly_readiness.stage_2_no_income') }}
      </p>
      <div v-else class="stage-rows">
        <div v-for="row in page.income.rows" :key="row.planned_id" class="income-row">
          <span class="spa-text-body k-ink income-name">{{ row.name }}</span>
          <span class="k-mono spa-text-body k-ink figure">{{ figuresText(row.expected) }}</span>
          <span
            :class="[
              'k-amount',
              row.received ? 'k-amount--in' : 'k-amount--out',
              'spa-text-body',
              'figure',
            ]"
          >
            {{ figuresText(row.actual) }}
          </span>
        </div>
      </div>
    </stage-card>

    <stage-card
      :number="3"
      title="monthly_readiness.stage_3_title"
      complete="monthly_readiness.stage_3_complete"
      :done="page.allocate.done"
      :busy="busy"
      quiet-mark
      @mark="(done) => mark(3, done)"
    >
      <p class="k-muted spa-text-body stage-text">
        {{
          t('monthly_readiness.stage_3_body', {
            from_month: monthName(page.allocate.from_year, page.allocate.from_month),
            to_month: thisMonth,
            new: page.allocate.new_count,
            skipped: page.allocate.skipped_count,
          })
        }}
      </p>
      <template #actions>
        <q-btn
          v-if="page.allocate.can_copy"
          unelevated
          size="sm"
          color="primary"
          icon="content_copy"
          :label="t('monthly_readiness.stage_3_copy')"
          :disable="busy"
          @click="copy"
        />
      </template>
    </stage-card>

    <stage-card
      :number="4"
      title="monthly_readiness.stage_4_title"
      complete="monthly_readiness.stage_4_complete"
      :done="page.bills.done"
      :busy="busy"
      @mark="(done) => mark(4, done)"
    >
      <p v-if="!page.bills.rows.length" class="k-muted spa-text-body stage-text">
        {{ t('monthly_readiness.stage_4_no_bills') }}
      </p>
      <div v-else class="stage-rows">
        <div v-for="(row, index) in page.bills.rows" :key="index" class="bill-row">
          <q-checkbox
            dense
            :model-value="row.seen"
            :aria-label="row.name"
            :disable="busy"
            @update:model-value="(value: boolean) => seen(row.planned_id, value)"
          />
          <span class="k-muted spa-text-small bill-day">{{ dayText(row.date) }}</span>
          <span class="k-ink spa-text-body bill-name">{{ row.name }}</span>
          <span class="k-muted spa-text-small bill-account">{{ row.account_name }}</span>
          <span class="k-amount k-amount--out spa-text-body figure">{{
            figuresText(row.amount)
          }}</span>
        </div>
      </div>
    </stage-card>

    <q-card flat class="k-surface stage-final">
      <div v-if="page.ready" class="ready">
        <q-icon name="check_circle" size="1.8rem" class="k-trend--pos" />
        <span class="k-heading spa-text-heading">{{ t('monthly_readiness.ready') }}</span>
      </div>
      <p v-else class="k-muted spa-text-body stage-text">
        {{ t('monthly_readiness.not_ready_hint') }}
      </p>
    </q-card>
  </div>
</template>

<style scoped>
.readiness {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.readiness-badge {
  padding: 4px 12px;
}
.readiness-household {
  margin: -12px 0 0;
}
.stage-text {
  margin: 8px 0 0;
}
.stage-rows {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 8px;
}
.income-row,
.bill-row {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.income-name,
.bill-name {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.figure {
  flex: none;
  width: 8rem;
  text-align: right;
}
.bill-day {
  flex: none;
  width: 3rem;
}
.bill-account {
  flex: none;
  width: 10rem;
  overflow-wrap: anywhere;
}
@media (max-width: 767.98px) {
  .bill-row {
    display: grid;
    grid-template-columns: auto 3rem minmax(0, 1fr) auto;
    grid-template-areas:
      'box day name figure'
      '. . account account';
    column-gap: 8px;
  }
  .bill-row > :first-child {
    grid-area: box;
  }
  .bill-day {
    grid-area: day;
  }
  .bill-name {
    grid-area: name;
  }
  .bill-account {
    grid-area: account;
    width: auto;
  }
  .bill-row .figure {
    grid-area: figure;
  }
  .figure {
    width: auto;
  }
}
.stage-final {
  padding: 20px;
  border-radius: 12px;
}
.ready {
  display: flex;
  align-items: center;
  gap: 12px;
}
</style>

<style>
.spa-page:has(.readiness) {
  max-width: 96rem;
}
</style>
