// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * One file of the import queue, and the two calls that send it: the parse, which
 * writes nothing, and the import. The file stays in the browser; each call sends it
 * again with what the queue holds for it.
 */
import { Notify } from 'quasar';
import { reactive } from 'vue';
import { api, sendFile } from '../../api/client';
import { onRefusal } from '../../api/session';
import type { components } from '../../generated/api';
import { t, translated } from '../../i18n';

export type Parse = components['schemas']['ImportParseResponse'];
export type Mapping = components['schemas']['ImportColumnMapping'];
export type Profile = components['schemas']['ImportProfile'];
export type Limits = components['schemas']['ImportLimitsResponse'];
export type Window = components['schemas']['TransferWindow'];
type Imported = components['schemas']['ImportResponse'];
type Skipped = components['schemas']['ImportSkippedRow'];

export type FileStatus = 'pending' | 'needs_mapping' | 'ready' | 'importing' | 'done' | 'failed';

export interface QueuedFile {
  readonly id: string;
  readonly file: File;
  readonly filename: string;
  profile: Profile;
  /** The server's last answer about the file. */
  parse: Parse | null;
  /** What the pickers hold; `null` until the importer or the reader chose. */
  mapping: Mapping | null;
  /** What the importer chose by itself (detection, a rule, an earlier file): the auto marks. */
  autoMapping: Mapping | null;
  accountId: number | null;
  expenseId: number | null;
  incomeId: number | null;
  skipDuplicates: boolean;
  remember: boolean;
  pattern: string;
  ruleId: number | null;
  rulePattern: string | null;
  /** The account came from the batch's default account, not from a choice. */
  fromBulk: boolean;
  status: FileStatus;
  statusMsg: string;
  imported: number;
  skipped: Skipped[];
  transferWindow: Window | null;
  /** Refused as a file imported before; the reader may import it again. */
  reimport: boolean;
  /** A parse of the file is on its way: its answer may still change where it stands. */
  parsing: boolean;
  /** The file was sent to be imported: no later change parses it again. */
  sentToImport: boolean;
}

/** What the settings step may change of a file. */
export type SettingsPatch = Partial<
  Pick<
    QueuedFile,
    'accountId' | 'expenseId' | 'incomeId' | 'skipDuplicates' | 'remember' | 'pattern'
  >
>;

/** The settings a later file inherits from an earlier one of the same format. */
export interface Carried {
  readonly profile: Profile;
  readonly expenseId: number | null;
  readonly incomeId: number | null;
  readonly skipDuplicates: boolean;
  readonly mapping: Mapping | null;
}

const COLUMNS = [
  'date',
  'amount',
  'description',
  'notes',
  'payee',
  'counterparty_account',
  'debit',
  'credit',
] as const;
export type Column = (typeof COLUMNS)[number];

/** A mapping that names no column is no mapping: the server reads that as "detect". */
function namesAColumn(mapping: Mapping | null): mapping is Mapping {
  return mapping !== null && COLUMNS.some((column) => mapping[column] != null);
}

/** The columns that still hold what the importer put there by itself. */
export function autoColumns(auto: Mapping | null, current: Mapping | null): ReadonlySet<Column> {
  if (auto === null || current === null) return new Set();
  return new Set(COLUMNS.filter((c) => auto[c] != null && auto[c] === current[c]));
}

/** The mapping as query parameters: only the fields that say something. */
function mappingQuery(mapping: Mapping | null): Partial<Mapping> {
  if (!namesAColumn(mapping)) return {};
  const query: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(mapping)) {
    if (value !== null && value !== '') query[name] = value;
  }
  return query as Partial<Mapping>;
}

interface Failure {
  readonly message?: string;
  readonly message_key?: string;
  readonly params?: Readonly<Record<string, string | number>>;
}

/** A refusal's words, in the reader's language when the server named a key. */
export function failureText(error: Failure | undefined): string {
  if (error === undefined) return '';
  const key = error.message_key;
  return (key === undefined ? undefined : translated(key, error.params)) ?? error.message ?? '';
}

export function newQueuedFile(upload: File, profile: Profile, skipDuplicates: boolean): QueuedFile {
  return reactive({
    id: crypto.randomUUID(),
    file: upload,
    filename: upload.name,
    profile,
    parse: null,
    mapping: null,
    autoMapping: null,
    accountId: null,
    expenseId: null,
    incomeId: null,
    skipDuplicates,
    remember: true,
    pattern: '',
    ruleId: null,
    rulePattern: null,
    fromBulk: false,
    status: 'pending',
    statusMsg: '',
    imported: 0,
    skipped: [],
    transferWindow: null,
    reimport: false,
    parsing: false,
    sentToImport: false,
  });
}

export function carried(file: QueuedFile): Carried {
  return {
    profile: file.profile,
    expenseId: file.expenseId,
    incomeId: file.incomeId,
    skipDuplicates: file.skipDuplicates,
    mapping: file.mapping,
  };
}

/**
 * Values an earlier file of the same format passes on, before the first parse: the
 * categories where none is chosen, Skip duplicates and the mapping. The statement's
 * account number is not known yet, so no account is inherited: the order stays the
 * old page's (`inherit_queue_settings`, its third branch; plan open question 3).
 */
export function inherit(file: QueuedFile, priors: readonly Carried[]): boolean {
  const prior = [...priors]
    .reverse()
    .find(
      (p) =>
        p.profile === file.profile &&
        (p.expenseId !== null || p.incomeId !== null || p.mapping !== null),
    );
  if (prior === undefined) return false;
  file.expenseId ??= prior.expenseId;
  file.incomeId ??= prior.incomeId;
  file.skipDuplicates = prior.skipDuplicates;
  if (file.mapping === null && prior.mapping !== null) {
    file.mapping = prior.mapping;
    file.autoMapping = prior.mapping;
  }
  return true;
}

function errorText(key: string | null, params: Readonly<Record<string, string>>): string | null {
  return key === null ? null : (translated(key, params) ?? null);
}

/** The parse's answer on the file: what it holds, and where it stands. */
function take(file: QueuedFile, answer: Parse, sent: Mapping | null): void {
  file.parse = answer;
  file.profile = answer.profile;
  if (answer.column_mapping !== null) file.mapping = answer.column_mapping;
  // What the importer chose on this parse. When the reader's own mapping was used,
  // the marks stay those of the guess it is compared with.
  if (answer.auto_mapping !== null) file.autoMapping = answer.auto_mapping;
  else if (!namesAColumn(sent)) file.autoMapping = null;
  file.accountId = answer.account_id;
  const error = errorText(answer.error_key, answer.error_params);
  if (answer.status === 'ok') {
    file.status = 'ready';
    file.statusMsg = t('import.rows_loaded', { count: answer.row_count });
  } else if (answer.status === 'needs_mapping') {
    file.status = 'needs_mapping';
    file.statusMsg = error ?? t('import.mapping_required');
  } else {
    file.status = 'failed';
    file.statusMsg = error ?? '';
  }
}

/**
 * The newest question per file; an older answer that arrives later is dropped. An
 * import is a question too, so a parse sent before it never answers after it.
 */
const asked = new WeakMap<QueuedFile, number>();

function ask(file: QueuedFile): number {
  const mine = (asked.get(file) ?? 0) + 1;
  asked.set(file, mine);
  return mine;
}

/**
 * A file sent to be imported, or imported, stays as the run left it: a change made
 * after it would import the same statement once more (into another account, say).
 */
export function settled(file: QueuedFile): boolean {
  return file.sentToImport || file.status === 'importing' || file.status === 'done';
}

/** Send the file with what it holds; its answer, or `null` when refused or overtaken. */
export async function parseFile(file: QueuedFile, newFile: boolean): Promise<Parse | null> {
  const mine = ask(file);
  file.parsing = true;
  const sent = file.mapping;
  try {
    const { data } = await api.POST('/api/v1/imports/parse', {
      params: {
        query: {
          filename: file.filename,
          profile: file.profile,
          account_id: file.accountId,
          expense_category_id: file.expenseId,
          income_category_id: file.incomeId,
          new_file: newFile,
          ...mappingQuery(sent),
        },
      },
      ...sendFile(file.file),
    });
    if (asked.get(file) !== mine || data === undefined) return null;
    take(file, data, sent);
    return data;
  } finally {
    if (asked.get(file) === mine) file.parsing = false;
  }
}

/** What only the upload's answer says: the rule, the pattern, where Remember starts. */
export function arrived(file: QueuedFile, answer: Parse, bulk: number | null): void {
  file.ruleId = answer.rule?.id ?? null;
  file.rulePattern = answer.rule?.filename_pattern ?? null;
  file.pattern = answer.filename_pattern;
  file.remember = answer.remember_mapping;
  file.fromBulk = bulk !== null && answer.rule === null && file.accountId === bulk;
}

export interface ImportChoices {
  readonly pairingDays: number;
  readonly allowReimport: boolean;
}

function done(file: QueuedFile, answer: Imported): void {
  file.status = 'done';
  file.imported = answer.imported_count;
  file.skipped = answer.skipped;
  file.transferWindow = answer.transfer_window;
  file.statusMsg = t('import.done', { count: answer.imported_count });
  if (answer.saved_rule_id != null) {
    file.ruleId = answer.saved_rule_id;
    file.rulePattern = answer.saved_rule_pattern ?? file.pattern;
  }
  if (answer.rule_error != null) {
    Notify.create({
      type: 'warning',
      message: t('import.rule_save_failed', { error: answer.rule_error }),
    });
  }
}

function importQuery(file: QueuedFile, choices: ImportChoices, expense: number, income: number) {
  return {
    filename: file.filename,
    account_id: file.accountId,
    default_expense_category_id: expense,
    default_income_category_id: income,
    skip_duplicates: file.skipDuplicates,
    allow_reimport: choices.allowReimport,
    profile: file.profile,
    pairing_days: choices.pairingDays,
    remember: file.remember,
    // What the pattern field shows is what is saved: the suggestion, else the name.
    filename_pattern: file.remember ? file.pattern || file.filename : null,
    ...mappingQuery(file.parse?.has_mapping_step === true ? file.mapping : null),
  };
}

/** Import one file. A refusal fails it with the server's words; it never throws. */
export async function importFile(file: QueuedFile, choices: ImportChoices): Promise<void> {
  ask(file);
  file.parsing = false;
  file.sentToImport = true;
  file.status = 'importing';
  file.statusMsg = '';
  file.reimport = false;
  const { expenseId, incomeId } = file;
  if (expenseId === null || incomeId === null) {
    file.status = 'failed';
    return;
  }
  let duplicate = false;
  const { data, error } = await api.POST('/api/v1/imports/', {
    params: { query: importQuery(file, choices, expenseId, incomeId) },
    ...sendFile(file.file),
    middleware: [onRefusal('duplicate_file', () => (duplicate = true))],
  });
  if (data !== undefined && 'import_run_id' in data) {
    done(file, data);
    return;
  }
  file.status = 'failed';
  file.statusMsg = failureText((error as { error?: Failure } | undefined)?.error);
  file.reimport = duplicate;
}
