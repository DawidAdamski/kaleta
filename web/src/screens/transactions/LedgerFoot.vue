<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Under the rows, in the same card (artboard `2a`): the count, the grouping, the paging. */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import { t, tPlural } from '../../i18n';
import { GROUPINGS, PAGE_SIZES, type Grouping, type PageSize } from './ledgerQuery';

const props = defineProps<{
  total: number;
  /** Recorded rows on this page; planned ones are not counted. */
  recorded: number;
  upcoming: number;
  page: number;
  pages: number;
  pageSize: PageSize;
  grouping: Grouping;
}>();
const emit = defineEmits<{
  page: [page: number];
  pageSize: [size: PageSize];
  grouping: [grouping: Grouping];
}>();

const first = computed(() => (props.page - 1) * props.pageSize + 1);
const groupingChoices = GROUPINGS.map((value) => ({
  value,
  label: t(`transactions.group_${value}`),
}));
</script>

<template>
  <div class="k-ledger-foot ledger-foot" data-ledger-foot>
    <span class="k-muted spa-text-small" data-ledger-count>
      <template v-if="total === 0 && upcoming > 0">{{
        tPlural('transactions.upcoming_only', upcoming)
      }}</template>
      <template v-else-if="total === 0">{{ t('transactions.no_results') }}</template>
      <template v-else>{{
        t('transactions.showing', { from: first, to: first + recorded - 1, total })
      }}</template>
    </span>
    <div class="spa-grow" />
    <span class="k-muted spa-text-small">{{ t('transactions.grouping') }}</span>
    <q-btn-toggle
      class="k-segment"
      dense
      unelevated
      no-caps
      toggle-text-color="info"
      :options="groupingChoices"
      :model-value="grouping"
      @update:model-value="(value: Grouping) => emit('grouping', value)"
    />
    <q-select
      class="k-select-sunken foot-size"
      dense
      options-dense
      borderless
      dropdown-icon="expand_more"
      :aria-label="t('transactions.page_size')"
      :options="[...PAGE_SIZES]"
      :model-value="pageSize"
      @update:model-value="(size: PageSize) => emit('pageSize', size)"
    />
    <div class="foot-pager">
      <icon-button
        icon="chevron_left"
        :name="t('common.previous')"
        :tooltip="false"
        :disable="page <= 1"
        @click="emit('page', page - 1)"
      />
      <span class="spa-text-small k-ink-2" data-ledger-page>{{
        t('transactions.page', { current: page, total: pages })
      }}</span>
      <icon-button
        icon="chevron_right"
        :name="t('common.next')"
        :tooltip="false"
        :disable="page >= pages"
        @click="emit('page', page + 1)"
      />
    </div>
  </div>
</template>

<style scoped>
.ledger-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.foot-size {
  width: 74px;
}
.foot-pager {
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>
