<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Under the rows, in the same card (artboard `2a`): the count, the grouping, the paging. */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import { t, tParts, tPlural } from '../../i18n';
import { countText } from '../../money';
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
/** The figures of the two lines, grouped as the ledger's amounts are. */
const showingValues = computed<Readonly<Record<string, string>>>(() => ({
  from: countText(first.value),
  to: countText(first.value + props.recorded - 1),
  total: countText(props.total),
}));
const pageValues = computed<Readonly<Record<string, string>>>(() => ({
  current: countText(props.page),
  total: countText(props.pages),
}));
const showing = tParts('transactions.showing');
const pageParts = tParts('transactions.page');

/** A piece with no letter in it, such as the dash of `1–50`, belongs to the figures. */
function isFigure(part: { text: string } | { param: string }): boolean {
  return 'param' in part || !/\p{L}/u.test(part.text);
}
const groupingChoices = GROUPINGS.map((value) => ({
  value,
  label: t(`transactions.group_${value}`),
}));
</script>

<template>
  <div class="k-ledger-foot ledger-foot" data-ledger-foot>
    <!-- 12.5px, the size `2a` gives both lines: the theme's field label carries it. -->
    <span class="k-field-label foot-text k-muted" data-ledger-count>
      <template v-if="total === 0 && upcoming > 0">{{
        tPlural('transactions.upcoming_only', upcoming)
      }}</template>
      <template v-else-if="total === 0">{{ t('transactions.no_results') }}</template>
      <template v-else
        ><span
          v-for="(part, index) in showing"
          :key="index"
          :class="{ 'k-mono': isFigure(part), 'k-ink': isFigure(part) }"
          >{{ 'param' in part ? showingValues[part.param] : part.text }}</span
        ></template
      >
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
      hide-dropdown-icon
      :aria-label="t('transactions.page_size')"
      :options="[...PAGE_SIZES]"
      :model-value="pageSize"
      @update:model-value="(size: PageSize) => emit('pageSize', size)"
    >
      <!-- `2a` draws a 15px muted chevron 5px after the number; Quasar's own is 24px. -->
      <template #append><q-icon name="expand_more" size="15px" class="k-muted" /></template>
    </q-select>
    <div class="foot-pager">
      <icon-button
        icon="chevron_left"
        :name="t('common.previous')"
        size="sm"
        class="k-row-action"
        :tooltip="false"
        :disable="page <= 1"
        @click="emit('page', page - 1)"
      />
      <span class="k-field-label foot-text" data-ledger-page
        ><span
          v-for="(part, index) in pageParts"
          :key="index"
          :class="{ 'k-mono': 'param' in part }"
          >{{ 'param' in part ? pageValues[part.param] : part.text }}</span
        ></span
      >
      <icon-button
        icon="chevron_right"
        :name="t('common.next')"
        size="sm"
        class="k-row-action"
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
  gap: 16px;
}
.foot-text {
  width: auto;
  flex: none;
}
.foot-text.k-muted {
  color: var(--k-muted);
}
/* As wide as "500" needs: 10px in, the figures, 5px, the chevron, 10px. */
.foot-size {
  width: 62px;
}
.foot-size :deep(.q-field__append) {
  padding-left: 5px;
}
.foot-pager {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
