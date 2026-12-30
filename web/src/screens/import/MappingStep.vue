<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 3 (artboard `2d`): the file on the left, its columns mapped on the right, so a
 * column is chosen while its values are in view. A field the importer filled in by
 * itself says so until the reader changes it.
 */
import { computed } from 'vue';
import { countText } from '../../money';
import { t, tPlural, type MessageKey } from '../../i18n';
import { autoColumns, type Column, type Mapping, type QueuedFile } from './queue';

const props = defineProps<{ file: QueuedFile }>();
const emit = defineEmits<{ change: [mapping: Mapping] }>();

/** Four rows of the file: enough to know a column, few enough to keep the pickers in view. */
const SAMPLE_ROWS = 4;
/** A cell longer than this is cut; the whole of it is on hover. */
const CELL_CHARS = 32;
/** Row numbers named in the warning before it says "and N more". */
const ROWS_LISTED = 8;
const UNMAPPED = -1;

const FIELDS: readonly { readonly column: Column; readonly label: MessageKey }[] = [
  { column: 'date', label: 'import.mapping_date' },
  { column: 'amount', label: 'import.mapping_amount' },
  { column: 'description', label: 'import.mapping_description' },
  { column: 'payee', label: 'import.mapping_payee' },
  { column: 'notes', label: 'import.mapping_notes' },
  { column: 'counterparty_account', label: 'import.mapping_counterparty' },
  { column: 'debit', label: 'import.mapping_debit' },
  { column: 'credit', label: 'import.mapping_credit' },
];

const auto = t('import.format_auto');
const DATE_FORMATS = [
  { value: '', label: auto },
  { value: '%Y-%m-%d', label: 'YYYY-MM-DD' },
  { value: '%d.%m.%Y', label: 'DD.MM.YYYY' },
  { value: '%d/%m/%Y', label: 'DD/MM/YYYY' },
  { value: '%m/%d/%Y', label: 'MM/DD/YYYY' },
  { value: '%d-%m-%Y', label: 'DD-MM-YYYY' },
];
const DECIMALS = [
  { value: '', label: auto },
  { value: ',', label: ',' },
  { value: '.', label: '.' },
];
const THOUSANDS = [
  { value: '', label: auto },
  { value: ' ', label: t('import.format_space') },
  { value: '.', label: '.' },
  { value: ',', label: ',' },
];

const parse = computed(() => props.file.parse);
const inspection = computed(() => parse.value?.inspection ?? null);
const EMPTY: Mapping = {
  date_format: '',
  decimal_separator: '',
  thousands_separator: '',
  amounts_negative_for_expenses: true,
};
const mapping = computed<Mapping>(() => props.file.mapping ?? EMPTY);
const autoMarks = computed(() => autoColumns(props.file.autoMapping, props.file.mapping));

/** "1: Data": the sample and the pickers name a column the same way. */
function columnLabel(index: number, header: string): string {
  const name = header.trim() || t('import.mapping_empty_header', { index: index + 1 });
  return `${index + 1}: ${name}`;
}

const columnOptions = computed(() => [
  { value: UNMAPPED, label: t('import.mapping_unmapped') },
  ...(inspection.value?.headers ?? []).map((h, i) => ({ value: i, label: columnLabel(i, h) })),
]);

const caption = computed(() => {
  const found = inspection.value;
  if (found === null) return '';
  return t('import.mapping_sample_caption', {
    delimiter: found.delimiter.replace('\t', 'TAB'),
    columns: tPlural('import.columns_count', found.headers.length, {
      count: countText(found.headers.length),
    }),
    encoding: parse.value?.encoding ?? '',
    rows: tPlural('import.rows_count', found.total_rows, { count: countText(found.total_rows) }),
  });
});

const sample = computed(() =>
  (inspection.value?.sample_rows ?? []).slice(0, SAMPLE_ROWS).map((row) =>
    (inspection.value?.headers ?? []).map((_h, i) => {
      const whole = (row[i] ?? '').trim();
      const shown = whole.length <= CELL_CHARS ? whole : `${whole.slice(0, CELL_CHARS - 1)}…`;
      return { whole, shown };
    }),
  ),
);

/** How many fields the importer filled in by itself, when it did. */
const hint = computed(() => {
  const found = autoMarks.value.size;
  return found > 0 ? tPlural('import.mapping_hint_detected', found) : t('import.mapping_hint');
});

/** A format chip names its kind beside its value: `decimal ,`, `thousands space`. */
function chipText(
  kind: 'import.format_date' | 'import.format_decimal' | 'import.format_thousands',
  options: readonly { value: string; label: string }[],
  value: string,
): string {
  const label = options.find((o) => o.value === value)?.label ?? value;
  if (kind === 'import.format_date' && value !== '') return label;
  // Inside the chip the value is part of a phrase: "thousands space".
  return t(kind, { value: label.toLocaleLowerCase() });
}

const errorLines = computed(() => (parse.value?.row_errors ?? []).map((e) => e.line));
const warning = computed(() => {
  const lines = errorLines.value;
  if (lines.length === 0) return '';
  let shown = lines.slice(0, ROWS_LISTED).join(', ');
  if (lines.length > ROWS_LISTED) {
    shown = t('import.parse_warning_more', { rows: shown, extra: lines.length - ROWS_LISTED });
  }
  return t('import.parse_warning', { count: lines.length, rows: shown });
});

function pickerValue(column: Column): number {
  return mapping.value[column] ?? UNMAPPED;
}

function setColumn(column: Column, value: number): void {
  emit('change', { ...mapping.value, [column]: value === UNMAPPED ? null : value });
}

function setFormat(
  name: 'date_format' | 'decimal_separator' | 'thousands_separator',
  value: string,
): void {
  emit('change', { ...mapping.value, [name]: value });
}

function setNegative(value: boolean): void {
  emit('change', { ...mapping.value, amounts_negative_for_expenses: value });
}
</script>

<template>
  <div class="k-mapping-grid import-mapping">
    <div class="k-surface import-mapping__card">
      <div class="spa-text-subheading k-heading">{{ t('import.mapping_sample') }}</div>
      <div class="k-mono k-muted k-import-caption import-mapping__caption">{{ caption }}</div>
      <q-markup-table v-if="inspection" flat dense class="k-table k-sample-table">
        <thead>
          <tr>
            <th
              v-for="(header, index) in inspection.headers"
              :key="index"
              class="k-eyebrow"
              :class="[
                index === mapping.amount ? 'text-right' : 'text-left',
                { 'import-mapping__narrow': index !== mapping.description },
              ]"
            >
              {{ columnLabel(index, header) }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, r) in sample" :key="r">
            <td
              v-for="(cell, index) in row"
              :key="index"
              class="k-mono"
              :class="[
                index === mapping.amount ? 'text-right' : 'text-left',
                { 'import-mapping__narrow': index !== mapping.description },
              ]"
            >
              {{ cell.shown }}
              <q-tooltip v-if="cell.shown !== cell.whole">{{ cell.whole }}</q-tooltip>
            </td>
          </tr>
        </tbody>
      </q-markup-table>
      <div v-if="warning" class="k-warning-strip import-mapping__strip">
        <q-icon name="info" size="17px" />
        <span class="k-import-note">{{ warning }}</span>
      </div>
      <!-- The rows that failed are counted and named by the strip; what blocks the
           whole file is said here. -->
      <div v-if="(parse?.file_errors.length ?? 0) > 0" class="import-mapping__errors">
        <div v-for="error in parse?.file_errors" :key="error" class="spa-text-body text-negative">
          {{ error }}
        </div>
      </div>
    </div>

    <div class="k-surface import-mapping__card">
      <div class="spa-text-subheading k-heading">{{ t('import.mapping_section') }}</div>
      <div class="spa-text-small k-muted import-mapping__hint">{{ hint }}</div>
      <div class="import-mapping__fields">
        <div v-for="field in FIELDS" :key="field.column" class="k-field-row">
          <span class="k-field-label">{{ t(field.label) }}</span>
          <q-select
            :model-value="pickerValue(field.column)"
            :options="columnOptions"
            emit-value
            map-options
            dense
            options-dense
            borderless
            dropdown-icon="expand_more"
            class="k-field-select import-mapping__picker"
            :class="{ 'k-field-select--unset': pickerValue(field.column) === UNMAPPED }"
            :aria-label="t(field.label)"
            @update:model-value="(value: number) => setColumn(field.column, value)"
          >
            <template #append>
              <span
                v-show="autoMarks.has(field.column)"
                class="k-auto-badge"
                :data-auto-field="field.column"
                >{{ t('import.auto_badge') }}</span
              >
            </template>
          </q-select>
        </div>
      </div>
      <div class="k-card-rule" />
      <div class="k-eyebrow k-muted import-mapping__formats-title">
        {{ t('import.mapping_formats') }}
      </div>
      <div class="import-mapping__formats">
        <q-select
          :model-value="mapping.date_format ?? ''"
          :options="DATE_FORMATS"
          :display-value="chipText('import.format_date', DATE_FORMATS, mapping.date_format ?? '')"
          emit-value
          map-options
          dense
          options-dense
          borderless
          dropdown-icon="expand_more"
          class="k-field-select k-field-select--chip"
          :aria-label="t('import.mapping_date_format')"
          @update:model-value="(value: string) => setFormat('date_format', value)"
        >
          <q-tooltip>{{ t('import.mapping_date_format') }}</q-tooltip>
        </q-select>
        <q-select
          :model-value="mapping.decimal_separator ?? ''"
          :options="DECIMALS"
          :display-value="
            chipText('import.format_decimal', DECIMALS, mapping.decimal_separator ?? '')
          "
          emit-value
          map-options
          dense
          options-dense
          borderless
          dropdown-icon="expand_more"
          class="k-field-select k-field-select--chip"
          :aria-label="t('import.mapping_decimal')"
          @update:model-value="(value: string) => setFormat('decimal_separator', value)"
        >
          <q-tooltip>{{ t('import.mapping_decimal') }}</q-tooltip>
        </q-select>
        <q-select
          :model-value="mapping.thousands_separator ?? ''"
          :options="THOUSANDS"
          :display-value="
            chipText('import.format_thousands', THOUSANDS, mapping.thousands_separator ?? '')
          "
          emit-value
          map-options
          dense
          options-dense
          borderless
          dropdown-icon="expand_more"
          class="k-field-select k-field-select--chip"
          :aria-label="t('import.mapping_thousands')"
          @update:model-value="(value: string) => setFormat('thousands_separator', value)"
        >
          <q-tooltip>{{ t('import.mapping_thousands') }}</q-tooltip>
        </q-select>
      </div>
      <q-checkbox
        dense
        color="info"
        :model-value="mapping.amounts_negative_for_expenses ?? true"
        :label="t('import.mapping_negative_expenses')"
        class="k-import-text k-ink-2 import-mapping__negative"
        @update:model-value="setNegative"
      />
      <slot />
    </div>
  </div>
</template>

<style scoped>
.import-mapping > .import-mapping__card {
  border-radius: 12px;
}
.import-mapping > .import-mapping__card {
  padding-top: 20px;
}
.import-mapping__caption {
  /* The artboard's 5px 0 16px, less 2px its taller line adds above. */
  margin: 1px 0 16px;
}
.k-sample-table,
.k-sample-table :deep(table) {
  background: transparent;
}
/* Rows 32px apart, as drawn: the theme's 8px padding sits on a taller line. */
.k-sample-table :deep(tbody td) {
  padding-top: 7px;
  padding-bottom: 7px;
}
.import-mapping__narrow {
  width: 1%;
  white-space: nowrap;
}
.import-mapping__strip {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 16px;
  padding: 11px 14px;
  border-radius: 8px;
}
.import-mapping__strip {
  color: var(--k-ink-2);
}
.import-mapping__strip .q-icon {
  color: var(--k-accent-text);
}
.import-mapping__errors {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 8px;
}
.import-mapping__hint {
  /* The theme's taller line holds 4px the artboard's 5px top margin gives. */
  margin: 1px 0 18px;
}
.import-mapping__fields {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.import-mapping__picker {
  flex: 1;
  min-width: 0;
}
/* Artboard `2d` draws a picker 34px tall: 8px round 12.5px text. */
.import-mapping__fields :deep(.q-field__control),
.import-mapping__fields :deep(.q-field__native),
.import-mapping__fields :deep(.q-field__marginal),
.import-mapping__formats :deep(.q-field__control),
.import-mapping__formats :deep(.q-field__native),
.import-mapping__formats :deep(.q-field__marginal) {
  min-height: 34px;
  height: 34px;
}
.import-mapping__formats-title {
  letter-spacing: 0.16em;
  /* The artboard's 12px below a 10px line, less what the eyebrow's taller line adds. */
  margin-bottom: 10px;
}
.import-mapping__formats {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.import-mapping__negative {
  margin-top: 14px;
  /* The checkbox row is 2px taller than the artboard's 16px box. */
  margin-bottom: -2px;
}
.import-mapping__negative :deep(.q-checkbox__label) {
  padding-left: 9px;
}
.import-mapping__fields :deep(.k-auto-badge) {
  margin-right: 4px;
}
/* The label and the column it reads share one centre line. */
.import-mapping__fields .k-field-label {
  padding-top: 3px;
}
.import-mapping__fields .k-field-select:not(.k-field-select--unset) :deep(.q-field__native) {
  padding-bottom: 3px;
}
.import-mapping__negative :deep(.q-checkbox__bg) {
  top: 0;
  left: 0;
  width: 16px;
  height: 16px;
  border-radius: 3px;
}
.import-mapping__negative :deep(.q-checkbox__inner) {
  width: 16px;
  min-width: 16px;
  height: 16px;
}
.k-sample-table th.k-eyebrow {
  letter-spacing: 0.06em;
  /* 30px as drawn: the theme's 8px sits on a taller line. */
  padding-top: 7px;
  padding-bottom: 7px;
}
</style>
