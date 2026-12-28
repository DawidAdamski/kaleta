<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The annual review of `?year=`: the year in numbers, the carry into the next, and
 * the commitments. Which years may be reviewed, and which one a missing or other
 * `?year=` means, the API says.
 */
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import { t } from '../../../i18n';
import CarryCard from './CarryCard.vue';
import CommitmentsCard from './CommitmentsCard.vue';
import SummaryCard from './SummaryCard.vue';

const route = useRoute();
const router = useRouter();

const asked = computed(() => {
  const raw = route.query.year;
  const year = Number(Array.isArray(raw) ? raw[0] : raw);
  return Number.isInteger(year) && year > 0 && year < 10000 ? year : null;
});

const {
  value: summary,
  failed,
  reload,
} = useAnswer(() =>
  api.GET('/api/v1/annual-review/summary', {
    params: { query: asked.value === null ? {} : { year: asked.value } },
  }),
);

const yearOptions = computed(() =>
  (summary.value?.years ?? []).map((year) => ({ value: year, label: String(year) })),
);

async function choose(year: number): Promise<void> {
  await router.replace({ query: { ...route.query, year: String(year) } });
  await reload();
}
</script>

<template>
  <page-title
    :title="t('annual_review.title')"
    :subtitle="
      summary ? t('annual_review.subtitle', { year: summary.year, next: summary.year + 1 }) : ''
    "
  >
    <q-select
      v-if="summary"
      class="anr-year"
      :model-value="summary.year"
      :options="yearOptions"
      emit-value
      map-options
      :label="t('annual_review.year')"
      @update:model-value="choose"
    />
  </page-title>
  <load-failed v-if="summary === null && failed" @retry="reload" />
  <template v-else-if="summary">
    <summary-card :summary="summary" />
    <carry-card :year="summary.year" />
    <commitments-card />
  </template>
</template>

<style scoped>
.anr-year {
  width: 128px;
}
</style>
