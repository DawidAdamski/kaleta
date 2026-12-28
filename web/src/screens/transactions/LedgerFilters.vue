<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The ledger's filters as one line of chips (artboard `2a`). Each change goes to the
 * screen at once, except the search, which waits until the typing stops.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import IconButton from '../../components/IconButton.vue';
import AppLink from '../../shell/AppLink.vue';
import { t } from '../../i18n';
import FilterChip from './FilterChip.vue';
import { filterCount, SEARCH_MAX, TYPES, type LedgerQuery } from './ledgerQuery';

export interface Choice {
  readonly value: number;
  readonly label: string;
}

const props = defineProps<{
  query: LedgerQuery;
  accounts: readonly Choice[];
  categories: readonly Choice[];
  tags: readonly Choice[];
  /** The household's members; `null` for a family of one, which has no "Added by". */
  members: readonly Choice[] | null;
}>();
const emit = defineEmits<{ change: [change: Partial<LedgerQuery>]; clear: [] }>();

/** How long the search waits for the typing to stop. */
const SEARCH_WAIT_MS = 300;

const typeChoices = TYPES.map((type) => ({ value: type, label: t(`common.${type}`) }));

/** `PKO Konto Główne` and `+2`: the first name picked, and how many more. */
function summary<Value>(
  picked: readonly Value[],
  choices: readonly { value: Value; label: string }[],
): [string, string] {
  const names = picked.flatMap((id) => choices.find((one) => one.value === id)?.label ?? []);
  const [first = '', ...rest] = names;
  return [first, rest.length ? `+${rest.length}` : ''];
}

function shortDay(iso: string | null): string {
  return iso === null ? '' : `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
}

const dates = computed(() =>
  props.query.date_from === null && props.query.date_to === null
    ? ''
    : `${shortDay(props.query.date_from)} → ${shortDay(props.query.date_to)}`.trim(),
);
const accountsText = computed(() => summary(props.query.account_ids, props.accounts));
const typesText = computed(() => summary(props.query.types, typeChoices));
const categoriesText = computed(() => summary(props.query.category_ids, props.categories));
const tagsText = computed(() => summary(props.query.tag_ids, props.tags));
const membersText = computed(() => summary(props.query.user_ids, props.members ?? []));
const count = computed(() => filterCount(props.query));

/** One type in or out of the filter; the list keeps the order the choices are offered in. */
function toggleType(type: (typeof TYPES)[number]): void {
  const on = props.query.types.includes(type)
    ? props.query.types.filter((one) => one !== type)
    : [...props.query.types, type];
  emit('change', { types: TYPES.filter((one) => on.includes(one)) });
}

const search = ref(props.query.search);
let waiting: ReturnType<typeof setTimeout> | undefined;
watch(
  () => props.query.search,
  (now) => {
    if (now !== search.value.trim()) search.value = now;
  },
);
function typed(text: string | number | null): void {
  search.value = String(text ?? '');
  clearTimeout(waiting);
  waiting = setTimeout(() => emit('change', { search: search.value.trim() }), SEARCH_WAIT_MS);
}
function clearSearch(): void {
  clearTimeout(waiting);
  search.value = '';
  emit('change', { search: '' });
}
onBeforeUnmount(() => clearTimeout(waiting));

/** What a long list shows while something is typed in its field. */
const typedIn = ref('');
function narrow(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typedIn.value = text.toLocaleLowerCase();
  });
}
function shown(choices: readonly Choice[]): Choice[] {
  return choices.filter((one) => one.label.toLocaleLowerCase().includes(typedIn.value));
}
</script>

<template>
  <div class="ledger-filters" data-filter-bar>
    <q-icon name="filter_list" size="18px" class="k-muted" />
    <span class="k-eyebrow filters-title">{{ t('transactions.filters') }}</span>

    <filter-chip
      :name="t('transactions.date_range')"
      :value="dates"
      @clear="emit('change', { date_from: null, date_to: null })"
    >
      <div class="filter-dates">
        <q-input
          dense
          clearable
          type="date"
          stack-label
          :label="t('transactions.date_from')"
          :model-value="query.date_from"
          @update:model-value="(day) => emit('change', { date_from: day ? String(day) : null })"
        />
        <q-input
          dense
          clearable
          type="date"
          stack-label
          :label="t('transactions.date_to')"
          :model-value="query.date_to"
          @update:model-value="(day) => emit('change', { date_to: day ? String(day) : null })"
        />
      </div>
    </filter-chip>

    <filter-chip
      :name="t('transactions.accounts')"
      :value="accountsText[0]"
      :extra="accountsText[1]"
      @clear="emit('change', { account_ids: [] })"
    >
      <q-select
        class="filter-select"
        dense
        multiple
        use-chips
        use-input
        emit-value
        map-options
        input-debounce="0"
        :label="t('transactions.accounts')"
        :options="shown(props.accounts)"
        :model-value="query.account_ids"
        @filter="narrow"
        @update:model-value="(ids: number[]) => emit('change', { account_ids: ids })"
      />
    </filter-chip>

    <filter-chip
      :name="t('transactions.types')"
      :value="typesText[0]"
      :extra="typesText[1]"
      @clear="emit('change', { types: [] })"
    >
      <q-list
        dense
        role="listbox"
        aria-multiselectable="true"
        :aria-label="t('transactions.filter_type_list')"
      >
        <q-item
          v-for="choice in typeChoices"
          :key="choice.value"
          clickable
          role="option"
          :aria-selected="query.types.includes(choice.value)"
          @click="toggleType(choice.value)"
        >
          <q-item-section side>
            <q-icon
              size="18px"
              :name="query.types.includes(choice.value) ? 'check_box' : 'check_box_outline_blank'"
            />
          </q-item-section>
          <q-item-section>{{ choice.label }}</q-item-section>
        </q-item>
      </q-list>
    </filter-chip>

    <filter-chip
      :name="t('transactions.categories')"
      :value="categoriesText[0]"
      :extra="categoriesText[1]"
      @clear="emit('change', { category_ids: [] })"
    >
      <q-select
        class="filter-select"
        dense
        multiple
        use-chips
        use-input
        emit-value
        map-options
        input-debounce="0"
        :label="t('transactions.categories')"
        :options="shown(props.categories)"
        :model-value="query.category_ids"
        @filter="narrow"
        @update:model-value="(ids: number[]) => emit('change', { category_ids: ids })"
      />
    </filter-chip>

    <filter-chip
      :name="t('transactions.filter_tag')"
      :value="tagsText[0]"
      :extra="tagsText[1]"
      @clear="emit('change', { tag_ids: [] })"
    >
      <q-select
        class="filter-select"
        dense
        multiple
        use-chips
        emit-value
        map-options
        :label="t('transactions.tags')"
        :options="props.tags"
        :model-value="query.tag_ids"
        @update:model-value="(ids: number[]) => emit('change', { tag_ids: ids })"
      />
    </filter-chip>

    <filter-chip
      v-if="props.members !== null"
      :name="t('transactions.added_by')"
      :value="membersText[0]"
      :extra="membersText[1]"
      @clear="emit('change', { user_ids: [] })"
    >
      <q-select
        class="filter-select"
        dense
        multiple
        use-chips
        emit-value
        map-options
        :label="t('transactions.added_by')"
        :options="props.members"
        :model-value="query.user_ids"
        @update:model-value="(ids: number[]) => emit('change', { user_ids: ids })"
      />
    </filter-chip>

    <filter-chip
      :name="t('transactions.search_description')"
      :value="query.search ? t('transactions.filter_chip_search', { text: query.search }) : ''"
      @clear="clearSearch"
    >
      <q-input
        class="filter-select"
        dense
        clearable
        autofocus
        :maxlength="SEARCH_MAX"
        :label="t('transactions.search_description')"
        :model-value="search"
        @update:model-value="typed"
      />
    </filter-chip>

    <!-- Not on artboard 2a: plan restyle-transactions-filter-chips (archived) kept this
         way to /tags, since removing a page's link is a navigation change, not a restyle. -->
    <app-link path="/tags" class="filter-manage">
      <icon-button icon="label" size="sm" class="k-muted" :name="t('transactions.manage_tags')" />
    </app-link>

    <div class="spa-grow" />
    <q-btn
      v-if="count > 0"
      flat
      dense
      no-caps
      class="k-clear-all spa-text-small spa-strong"
      :label="t('transactions.clear_all_n', { count })"
      @click="emit('clear')"
    />
  </div>
</template>

<style scoped>
.ledger-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--k-surface);
  box-shadow: var(--k-card-shadow);
}
.filters-title {
  margin-right: 4px;
  /* The eyebrow's .2em is the page's; `2a` tracks this label at .16em. */
  letter-spacing: 0.16em;
}
.filter-dates {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 160px;
}
.filter-select {
  width: 256px;
}
.filter-manage {
  display: inline-flex;
  /* The icon is the link: no underline under a picture. */
  text-decoration: none;
}
</style>
