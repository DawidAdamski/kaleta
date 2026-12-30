// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The import queue in the browser: which step the work is on, where the reader may
 * stand, what a later file inherits and when leaving asks first. Ported from the
 * unit tests of the NiceGUI page (`tests/unit/views/test_import_*.py`).
 */
import { Notify } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { ImportQueue, autoColumns } from '../src/screens/import/queue';
import {
  inherit,
  newQueuedFile,
  type FileStatus,
  type Mapping,
  type Parse,
  type QueuedFile,
} from '../src/screens/import/queuedFile';
import {
  ALL_STEPS,
  STEP_CONFIRM,
  STEP_FORMAT,
  STEP_MAPPING,
  STEP_PREVIEW,
  STEP_SETTINGS,
  STEP_UPLOAD,
  canContinue,
  clampViewed,
  nextStep,
  prevStep,
  stepsFor,
} from '../src/screens/import/wizard';
import { mockFetch, session } from './support';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: vi.fn(),
  path: () => '/import',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
  // Quasar is not installed here, so its toast is only a stand-in.
  Object.assign(Notify, { create: vi.fn() });
});

const MAPPING: Mapping = {
  date: 0,
  amount: 1,
  description: 2,
  date_format: '',
  decimal_separator: '',
  thousands_separator: '',
  amounts_negative_for_expenses: true,
};

function answer(changes: Partial<Parse> = {}): Parse {
  return {
    filename: 'wyciag.csv',
    profile: 'generic',
    status: 'ok',
    encoding: 'UTF-8',
    error_key: null,
    error_params: {},
    file_errors: [],
    row_errors: [],
    has_mapping_step: true,
    inspection: null,
    column_mapping: MAPPING,
    detected_mapping: MAPPING,
    auto_mapping: MAPPING,
    metadata: null,
    row_count: 2,
    preview: [],
    counts: { expense: 1, income: 1, transfer: 0 },
    rule: null,
    filename_pattern: 'wyciag*.csv',
    account_id: null,
    statement_match: null,
    remember_mapping: true,
    readiness: { stage: 'settings', reason_key: 'import.select_account_hint', reason_params: {} },
    currency_warning: false,
    ...changes,
  };
}

function file(status: FileStatus, parse: Parse | null = answer()): QueuedFile {
  const queued = newQueuedFile(new File(['x'], 'wyciag.csv'), 'generic', true);
  queued.status = status;
  queued.parse = parse;
  return queued;
}

function queueOf(...files: QueuedFile[]): ImportQueue {
  const queue = new ImportQueue(() => ({ skipDuplicates: true, pairingDays: 3 }));
  queue.files.value = files;
  queue.activeId.value = files[0]?.id ?? null;
  return queue;
}

test('the work stands where the file is: upload, mapping, settings, preview, confirm', () => {
  expect(queueOf().reachable.value).toBe(STEP_UPLOAD);
  expect(queueOf(file('pending', null)).reachable.value).toBe(STEP_UPLOAD);
  const mapping = answer({ status: 'needs_mapping' });
  mapping.readiness = { stage: 'mapping', reason_key: null, reason_params: {} };
  expect(queueOf(file('needs_mapping', mapping)).reachable.value).toBe(STEP_MAPPING);
  expect(queueOf(file('ready')).reachable.value).toBe(STEP_SETTINGS);
  const ready = answer({ readiness: { stage: 'preview', reason_key: null, reason_params: {} } });
  expect(queueOf(file('ready', ready)).reachable.value).toBe(STEP_PREVIEW);
  // A file being imported has not gone backwards; a done one is on Confirm.
  expect(queueOf(file('importing')).reachable.value).toBe(STEP_PREVIEW);
  expect(queueOf(file('done')).reachable.value).toBe(STEP_CONFIRM);
  expect(queueOf(file('failed')).reachable.value).toBe(STEP_UPLOAD);
});

test('a bank profile has no mapping step, and its node is no step to stand on', () => {
  expect(stepsFor(true)).toEqual(ALL_STEPS);
  expect(stepsFor(false)).not.toContain(STEP_MAPPING);
  const wise = answer({ profile: 'wise', has_mapping_step: false });
  wise.readiness = { stage: 'preview', reason_key: null, reason_params: {} };
  expect(queueOf(file('ready', wise)).walkable.value).toEqual([
    STEP_FORMAT,
    STEP_UPLOAD,
    STEP_SETTINGS,
    STEP_PREVIEW,
  ]);
});

test('Back and Continue stop at the ends, and Continue only towards finished work', () => {
  expect(prevStep(STEP_FORMAT, ALL_STEPS)).toBe(STEP_FORMAT);
  expect(nextStep(STEP_CONFIRM, ALL_STEPS)).toBe(STEP_CONFIRM);
  expect(nextStep(STEP_UPLOAD, stepsFor(false))).toBe(STEP_SETTINGS);
  expect(canContinue(STEP_UPLOAD, STEP_SETTINGS, ALL_STEPS)).toBe(true);
  expect(canContinue(STEP_SETTINGS, STEP_SETTINGS, ALL_STEPS)).toBe(false);
});

test('a reader is kept on a step the work has reached, forward first', () => {
  expect(clampViewed(STEP_PREVIEW, STEP_MAPPING, ALL_STEPS)).toBe(STEP_MAPPING);
  // A switch to a bank profile under a reader on Mapping lands on Settings.
  expect(clampViewed(STEP_MAPPING, STEP_PREVIEW, stepsFor(false))).toBe(STEP_SETTINGS);
});

test('a finished queue is terminal; leaving asks while a file waits or a run goes', () => {
  expect(queueOf().terminal.value).toBe(false);
  expect(queueOf().guarded.value).toBe(false);
  expect(queueOf(file('done'), file('failed')).terminal.value).toBe(true);
  expect(queueOf(file('done'), file('failed')).guarded.value).toBe(false);
  expect(queueOf(file('done'), file('ready')).guarded.value).toBe(true);
  for (const status of ['pending', 'needs_mapping', 'importing'] as const) {
    expect(queueOf(file(status)).terminal.value).toBe(false);
  }
  const running = queueOf(file('done'));
  running.importing.value = true;
  expect(running.guarded.value).toBe(true);
});

test('a column keeps its auto mark until the reader moves it', () => {
  const moved = { ...MAPPING, description: 0 };
  expect([...autoColumns(MAPPING, MAPPING)]).toEqual(['date', 'amount', 'description']);
  expect([...autoColumns(MAPPING, moved)]).toEqual(['date', 'amount']);
  expect(autoColumns(null, MAPPING).size).toBe(0);
});

test('a later file of the same format inherits categories and mapping, never the account', () => {
  const earlier = file('ready');
  earlier.accountId = 4;
  earlier.expenseId = 7;
  earlier.incomeId = 8;
  earlier.skipDuplicates = false;
  earlier.mapping = MAPPING;
  const later = file('pending', null);
  expect(inherit(later, [{ ...earlier }])).toBe(true);
  expect(later).toMatchObject({
    accountId: null,
    expenseId: 7,
    incomeId: 8,
    skipDuplicates: false,
  });
  expect(later.autoMapping).toEqual(MAPPING);

  const mbank = newQueuedFile(new File(['x'], 'mbank.csv'), 'mbank', true);
  expect(inherit(mbank, [{ ...earlier }])).toBe(false);
});

test('a run reviews transfers over the span of its files’ own windows', () => {
  const first = file('done');
  first.transferWindow = { date_from: '2026-03-29', date_to: '2026-05-03' };
  const second = file('done');
  second.transferWindow = { date_from: '2026-02-26', date_to: '2026-04-03' };
  const failed = file('failed');
  failed.transferWindow = { date_from: '2025-01-01', date_to: '2027-01-01' };
  expect(queueOf(first, second, failed).transferWindow.value).toEqual({
    date_from: '2026-02-26',
    date_to: '2026-05-03',
  });
  expect(queueOf(file('ready')).transferWindow.value).toBeNull();
});

test('an upload is parsed with what the queue holds, and the answer places the reader', async () => {
  const sent = mockFetch({
    '/api/v1/imports/parse': Response.json(
      answer({ rule: null, account_id: 4, filename_pattern: 'wyciag*.csv' }),
    ),
  });
  const queue = queueOf();
  queue.bulkAccountId.value = 4;
  const limits = {
    profiles: [],
    accepted_extensions: ['.csv'],
    max_upload_bytes: 1024,
    max_rows: 5000,
    max_files: 20,
  };
  await queue.addAll([new File(['date,amount\n'], 'wyciag.csv')], limits);
  expect(sent.map((s) => s.path)).toEqual(['/api/v1/imports/parse']);
  const [queued] = queue.files.value;
  expect(queued).toMatchObject({ status: 'ready', accountId: 4, fromBulk: true });
  expect(queue.viewed.value).toBe(STEP_SETTINGS);

  // Too large for the server's cap: refused here, and nothing is sent.
  await queue.addAll([new File(['x'.repeat(2048)], 'duzy.csv')], limits);
  expect(sent).toHaveLength(1);
  expect(queue.files.value).toHaveLength(1);
});
