// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { defineComponent, h } from 'vue';
import { api, connectApi } from '../src/api/client';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import { csvText } from '../src/screens/reports/csv';
import IncomeStatementScreen from '../src/screens/reports/IncomeStatementScreen.vue';
import type { ReportPeriod } from '../src/screens/reports/period';
import PeriodControls from '../src/screens/reports/PeriodControls.vue';
import ReportFrame from '../src/screens/reports/ReportFrame.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, refusal, session } from './support';

const PERIOD = '/api/v1/reports/period';
const STATEMENT = '/api/v1/reports/income-statement';
const SPENDING = '/api/v1/reports/spending-by-category';
const period = {
  year: 2026,
  month: 3,
  start: '2026-03-01',
  end: '2026-03-18',
  years: [2025, 2026],
};
const statement = {
  year: 2026,
  month: 3,
  income_by_category: [{ category: 'Pensja', amount: '5000.00' }],
  expense_by_category: [
    { category: 'Czynsz', amount: '1800.00' },
    { category: 'Jedzenie, "na mieście"', amount: '420.50' },
  ],
  total_income: '5000.00',
  total_expenses: '2220.50',
  net: '2779.50',
  loans: [{ direction: 'out', amount: '400.00' }],
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/reports/income-statement',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  document.body.innerHTML = '';
  await loadLanguage('en');
});

/** What `fetch` was asked for, with the query: `mockFetch` keeps only the path. */
function addresses(): string[] {
  const asked: string[] = [];
  const answer = globalThis.fetch;
  vi.stubGlobal('fetch', (input: Request) => {
    asked.push(new URL(input.url).pathname + new URL(input.url).search);
    return answer(input);
  });
  return asked;
}

async function open(component: Parameters<typeof mount>[0], currency = 'EUR') {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ currency }));
  const wrapper = mount(component, {
    attachTo: document.body,
    global: {
      plugins: [pinia, [Quasar, { plugins: { Notify } }]],
      // A canvas is not drawn here; the chart has tests of its own in the browser.
      stubs: { EChart: true },
    },
  });
  await flushPromises();
  return wrapper;
}

test('the income statement opens on the month the API names, in the member currency', async () => {
  mockFetch({ [PERIOD]: Response.json(period), [STATEMENT]: Response.json(statement) });
  const asked = addresses();
  const page = await open(IncomeStatementScreen);

  expect(asked).toEqual([PERIOD, `${STATEMENT}?year=2026&month=3`]);
  const figures = page.findAll('[data-report-figure]').map((figure) => figure.text());
  expect(figures).toEqual(['5,000.00 EUR', '2,220.50 EUR', '2,779.50 EUR']);
  expect(page.text()).toContain(t('reports_lib.loans_out'));
  expect(page.text()).toContain('400.00 EUR');
});

test('the export is the statement as CSV, quoted where a name needs it', async () => {
  mockFetch({ [PERIOD]: Response.json(period), [STATEMENT]: Response.json(statement) });
  const page = await open(IncomeStatementScreen);

  const link = page.get('a[download]');
  expect(link.attributes('download')).toBe('income_statement_2026_03.csv');
  const href = link.attributes('href') ?? '';
  expect(href.startsWith('data:text/csv;charset=utf-8,')).toBe(true);
  expect(decodeURIComponent(href.split(',').slice(1).join(','))).toBe(
    '\uFEFFType,Category,Amount\n' +
      'income,Pensja,5000.00\n' +
      'expense,Czynsz,1800.00\n' +
      'expense,"Jedzenie, ""na mieście""",420.50\n' +
      'loan,Lent or repaid,400.00\n',
  );
});

test('a month with nothing in it shows the empty state and no export', async () => {
  const empty = {
    ...statement,
    income_by_category: [],
    expense_by_category: [],
    loans: [],
    total_income: '0',
    total_expenses: '0',
    net: '0',
  };
  mockFetch({ [PERIOD]: Response.json(period), [STATEMENT]: Response.json(empty) });
  const page = await open(IncomeStatementScreen);

  expect(page.text()).toContain(t('reports_lib.empty_title'));
  expect(page.find('a[download]').exists()).toBe(false);
  expect(page.find('[data-report-figure]').exists()).toBe(false);
});

test('a statement without loan money has no loans table', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [STATEMENT]: Response.json({ ...statement, loans: [] }),
  });
  const page = await open(IncomeStatementScreen);
  expect(page.text()).not.toContain(t('reports_lib.loans'));
});

test('a report that does not load offers to try again, and does', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [STATEMENT]: [refusal(500, 'error'), Response.json(statement)],
  });
  const page = await open(IncomeStatementScreen);
  const retry = page.findAll('button').find((b) => b.text() === t('common.try_again'));
  if (retry === undefined) throw new Error('No way to try again');
  await retry.trigger('click');
  await flushPromises();
  expect(page.findAll('[data-report-figure]')).toHaveLength(3);
});

test('of two answers, only the one to the last question is shown', async () => {
  let first: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (first = resolve));
  mockFetch({
    [PERIOD]: Response.json(period),
    [STATEMENT]: [slow, Response.json({ ...statement, total_income: '7000.00' })],
  });
  const page = await open(IncomeStatementScreen);
  // The member picks another month while the first answer is on its way.
  page
    .findComponent(PeriodControls)
    .vm.$emit('update:modelValue', { kind: 'month', year: 2025, month: 12 });
  await flushPromises();
  first(Response.json(statement));
  await flushPromises();
  expect(page.findAll('[data-report-figure]')[0]?.text()).toBe('7,000.00 EUR');
});

/** A report over a range of days, as the next lanes build them. */
const RangeReport = defineComponent({
  setup() {
    const load = (chosen: ReportPeriod | null) => {
      if (chosen?.kind !== 'range') throw new Error('A range report');
      return api.GET(SPENDING, { params: { query: { start: chosen.start, end: chosen.end } } });
    };
    return () =>
      h(
        ReportFrame,
        { title: 'Spending', description: 'By category', periods: ['range', 'month'], load },
        { default: () => h('div', { 'data-shown': '' }, 'shown') },
      );
  },
});

test('a range the API refuses is told at its field, not as a toast or an empty report', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [SPENDING]: refusal(422, 'validation_error', {
      message_key: 'errors.report.range_too_long',
      params: { days: '366' },
      field: 'end',
    }),
  });
  const page = await open(RangeReport);
  const notify = vi.spyOn(Notify, 'create');
  // The frame reads it when it opens; ask again with a toast spy in place.
  page
    .findComponent(PeriodControls)
    .vm.$emit('update:modelValue', { kind: 'range', start: '2025-01-01', end: '2026-01-04' });
  await flushPromises();

  expect(page.text()).toContain(t('errors.report.range_too_long', { days: '366' }));
  expect(notify).not.toHaveBeenCalled();
  expect(page.find('[data-shown]').exists()).toBe(false);
  expect(page.text()).not.toContain(t('common.try_again'));
  expect(page.text()).not.toContain(t('reports_lib.empty_title'));
});

test('a cell with a comma, a quote or a line break is quoted, as Python writes it', () => {
  const text = csvText({ name: 'x.csv', header: ['a', 'b'], rows: [['1,5', 'say "hi"\nthere']] });
  expect(text).toBe('a,b\n"1,5","say ""hi""\nthere"\n');
});

test('a cell a spreadsheet would run as a formula is written as text (KAL-SEC-007)', () => {
  const text = csvText({
    name: 'x.csv',
    header: ['name', 'amount'],
    rows: [
      ['=HYPERLINK(1)', '-12.50'],
      ['+Sklep', '+9 240.00'],
      ['-Opłaty', '-22%'],
      ['@pilne', '1234.50'],
      ['\t=1+1', ''],
      ['\r=1+1', 'LIDL WARSZAWA'],
      ['\n=1+1', 'x;-12.50'],
      ['＝1+1', '＠SUM(1)'],
      ['2026;=1+1', 'x;=HYPERLINK(1)'],
      ['x; =1+1', 'a;b'],
      ['-1\n&HYPERLINK(A1)', '-1\t&HYPERLINK(A1)'],
      ['+1\r\n*SUM(A1:A9)', '-1;&HYPERLINK(A1)'],
    ],
  });
  expect(text).toBe(
    'name,amount\n' +
      "'=HYPERLINK(1),-12.50\n" +
      "'+Sklep,+9 240.00\n" +
      "'-Opłaty,-22%\n" +
      "'@pilne,1234.50\n" +
      "\t'=1+1,\n" +
      '"\r\'=1+1",LIDL WARSZAWA\n' +
      '"\n\'=1+1",x;-12.50\n' +
      "'＝1+1,'＠SUM(1)\n" +
      "2026;'=1+1,x;'=HYPERLINK(1)\n" +
      "x;' =1+1,a;b\n" +
      '"\'-1\n&HYPERLINK(A1)",\'-1\t&HYPERLINK(A1)\n' +
      '"\'+1\r\n*SUM(A1:A9)",\'-1;&HYPERLINK(A1)\n',
  );
});
