// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The import queue: the files of one import, in this browser only.
 *
 * The owner decided that the queue never leaves the browser (KAL-CSV-042): the
 * server parses each upload, answers, and keeps nothing. A change of format,
 * mapping or settings sends the file again, and the answer says where the file
 * stands. Leaving the page drops the queue; the page asks first.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { t } from '../../i18n';
import {
  arrived,
  carried,
  importFile,
  inherit,
  newQueuedFile,
  parseFile,
  settled,
  type Carried,
  type FileStatus,
  type Limits,
  type Mapping,
  type Parse,
  type Profile,
  type QueuedFile,
  type SettingsPatch,
  type Window,
} from './queuedFile';
import {
  STAGE_STEPS,
  STEP_CONFIRM,
  STEP_FORMAT,
  STEP_PREVIEW,
  STEP_UPLOAD,
  clampViewed,
  nextStep,
  prevStep,
  stepsFor,
} from './wizard';

export { autoColumns } from './queuedFile';
export type { Column, Mapping, QueuedFile, SettingsPatch } from './queuedFile';

const TERMINAL: ReadonlySet<FileStatus> = new Set(['done', 'failed']);
/** Statuses whose account the batch's default account may no longer change. */
const BULK_LOCKED: ReadonlySet<FileStatus> = new Set(['done', 'failed', 'importing']);

export interface Preferences {
  readonly skipDuplicates: boolean;
  readonly pairingDays: number;
}

/** The step a file's work is on: its stage from the server, or what its status says. */
function workStep(file: QueuedFile | null): number {
  if (file === null) return STEP_UPLOAD;
  if (file.status === 'importing') return STEP_PREVIEW;
  if (file.status === 'done') return STEP_CONFIRM;
  if (file.status === 'failed' || file.parse === null) return STEP_UPLOAD;
  return STAGE_STEPS[file.parse.readiness.stage] ?? STEP_UPLOAD;
}

function announce(file: QueuedFile, answer: Parse, inherited: boolean): void {
  let message: string | null = null;
  if (answer.statement_match?.ambiguous === true) {
    Notify.create({ type: 'warning', message: t('errors.account.ambiguous_external_number') });
    return;
  }
  if (answer.rule !== null) {
    message = t('import.rule_applied', { pattern: answer.rule.filename_pattern });
  } else if (answer.statement_match?.auto_matched === true) {
    message = t('import.queue_inherited');
  } else if (inherited && file.status !== 'failed') {
    message = t('import.queue_inherited');
  } else if (file.fromBulk) {
    message = t('import.bulk_applied');
  }
  if (message !== null) Notify.create({ type: 'info', message });
}

export class ImportQueue {
  readonly files = ref<QueuedFile[]>([]);
  readonly activeId = ref<string | null>(null);
  /** The step on screen. The page opens on Format: which bank is the first question. */
  readonly viewed = ref(STEP_FORMAT);
  /** The reader picked a step for themselves; an upload no longer moves them. */
  readonly stepChosen = ref(false);
  /** The summary of a finished run is on screen; its step is Confirm. */
  readonly runFinished = ref(false);
  readonly importing = ref(false);
  /** The format chosen on the Format step: every file uploaded next starts on it. */
  readonly defaultProfile = ref<Profile>('generic');
  readonly bulkAccountId = ref<number | null>(null);
  /** The last run's settings, for a queue that has no other file to inherit from. */
  readonly lastSettings = shallowRef<Carried | null>(null);

  readonly active = computed(
    () => this.files.value.find((f) => f.id === this.activeId.value) ?? null,
  );

  /** Where the work is: the active file's stage, or Confirm after a run. */
  readonly reachable = computed(() =>
    this.runFinished.value ? STEP_CONFIRM : workStep(this.active.value),
  );

  /** The steps the reader may stand on: the file's own, up to the work's. */
  readonly walkable = computed(() => {
    const file = this.active.value;
    const ceiling = workStep(file);
    const walk = stepsFor(file?.parse?.has_mapping_step ?? true).filter((s) => s <= ceiling);
    if (this.runFinished.value && !walk.includes(STEP_CONFIRM)) walk.push(STEP_CONFIRM);
    return walk;
  });

  /** Files Import would take now: ready, with no parse on its way that may change that. */
  readonly importable = computed(() =>
    this.files.value.filter((f) => f.status === 'ready' && !f.parsing),
  );

  readonly readyCount = computed(() => this.importable.value.length);

  /** Files of a drop not parsed yet: they hold a place in the queue already. */
  private pending = 0;

  readonly terminal = computed(
    () => this.files.value.length > 0 && this.files.value.every((f) => TERMINAL.has(f.status)),
  );

  /** Leaving now would throw away work: a file still waits, or a run is going. */
  readonly guarded = computed(
    () => this.importing.value || (this.files.value.length > 0 && !this.terminal.value),
  );

  /** The days a run's transfer review covers: the span of its files' own windows. */
  readonly transferWindow = computed<Window | null>(() => {
    const windows = this.files.value
      .filter((f) => f.status === 'done')
      .flatMap((f) => (f.transferWindow === null ? [] : [f.transferWindow]));
    if (windows.length === 0) return null;
    // ISO dates order as text.
    const from = windows.map((w) => w.date_from).sort()[0] as string;
    const to = windows
      .map((w) => w.date_to)
      .sort()
      .reverse()[0] as string;
    return { date_from: from, date_to: to };
  });

  constructor(private readonly preferences: () => Preferences) {}

  /** Show a step that exists and that the work has reached; `follow` goes with the work. */
  sync(follow = false): void {
    const walk = this.walkable.value;
    const last = walk[walk.length - 1] ?? STEP_UPLOAD;
    this.viewed.value = follow ? last : clampViewed(this.viewed.value, last, walk);
  }

  goto(step: number): void {
    this.viewed.value = step;
    this.stepChosen.value = true;
    this.sync();
  }

  goBack(): void {
    this.goto(prevStep(this.viewed.value, this.walkable.value));
  }

  goForward(): void {
    this.goto(nextStep(this.viewed.value, this.walkable.value));
  }

  select(id: string): void {
    this.activeId.value = id;
    this.sync();
  }

  remove(id: string): void {
    this.files.value = this.files.value.filter((f) => f.id !== id);
    if (this.activeId.value === id) this.activeId.value = this.files.value[0]?.id ?? null;
    if (this.files.value.length === 0) this.runFinished.value = false;
    this.sync();
  }

  /** A new run: the last file's settings carry over to the next one. */
  startNew(): void {
    const last = this.files.value[this.files.value.length - 1];
    if (last !== undefined) this.lastSettings.value = carried(last);
    this.files.value = [];
    this.activeId.value = null;
    this.runFinished.value = false;
    this.stepChosen.value = false;
    this.sync(true);
  }

  private priors(file: QueuedFile): Carried[] {
    const others = this.files.value.filter((f) => f.id !== file.id).map(carried);
    if (others.length > 0) return others;
    return this.lastSettings.value === null ? [] : [this.lastSettings.value];
  }

  /** One file dropped on the page: inherited values, the batch account, then the parse. */
  private async add(upload: File): Promise<void> {
    const file = newQueuedFile(
      upload,
      this.defaultProfile.value,
      this.preferences().skipDuplicates,
    );
    const inherited = inherit(file, this.priors(file));
    const bulk = this.bulkAccountId.value;
    file.accountId = bulk;
    const answer = await parseFile(file, true);
    if (answer === null) return;
    arrived(file, answer, bulk);
    this.files.value.push(file);
    announce(file, answer, inherited);
    // A fresh file takes the reader to what it needs, unless they walked off the
    // upload step meanwhile: then it waits in the queue.
    const takesFocus = !this.stepChosen.value || this.viewed.value === STEP_UPLOAD;
    if (takesFocus || this.activeId.value === null) this.activeId.value = file.id;
    this.runFinished.value = false;
    this.sync(takesFocus);
  }

  /** Files from the drop zone. A finished run is cleared first, once for the whole drop. */
  async addAll(uploads: readonly File[], limits: Limits): Promise<void> {
    if (this.terminal.value) {
      const hadFailed = this.files.value.some((f) => f.status === 'failed');
      this.startNew();
      if (hadFailed) Notify.create({ type: 'info', message: t('import.queue_reset_failed') });
    }
    const room = Math.max(limits.max_files - this.files.value.length - this.pending, 0);
    if (uploads.length > room) {
      Notify.create({
        type: 'warning',
        message: t('import.too_many_files', { count: limits.max_files }),
      });
    }
    const limitMb = Math.floor(limits.max_upload_bytes / (1024 * 1024));
    const taken = uploads.slice(0, room);
    const tooLarge = taken.filter((u) => u.size > limits.max_upload_bytes);
    if (tooLarge.length > 0) {
      Notify.create({
        type: 'negative',
        message: t('import.file_too_large', { limit_mb: limitMb }),
      });
    }
    const fitting = taken.filter((u) => u.size <= limits.max_upload_bytes);
    this.pending += fitting.length;
    // One after another, in the order dropped: a later file inherits from the
    // earlier ones of the same drop, as on the old page.
    for (const upload of fitting) {
      try {
        await this.add(upload);
      } finally {
        this.pending -= 1;
      }
    }
  }

  /** The format chosen on the Format step: the page default, and the active file's. */
  async chooseProfile(profile: Profile): Promise<void> {
    this.defaultProfile.value = profile;
    const file = this.active.value;
    if (file === null || settled(file)) return;
    file.profile = profile;
    if (profile === 'mbank') {
      file.mapping = null;
      file.autoMapping = null;
    }
    await parseFile(file, false);
    this.sync();
  }

  async changeMapping(file: QueuedFile, mapping: Mapping): Promise<void> {
    if (settled(file)) return;
    file.mapping = mapping;
    await parseFile(file, false);
    this.sync();
  }

  /**
   * A setting changed. The account and the categories decide whether the file is
   * ready, so the file goes to the server again, and its answer says why not.
   */
  async changeSettings(file: QueuedFile, patch: SettingsPatch): Promise<void> {
    if (settled(file)) return;
    Object.assign(file, patch);
    file.fromBulk = false;
    const decides = ['accountId', 'expenseId', 'incomeId'].some((name) => name in patch);
    if (!decides) return;
    await parseFile(file, false);
    this.sync();
  }

  /** The batch's account, for every file without a rule and without a choice of its own. */
  async chooseBulkAccount(accountId: number | null): Promise<void> {
    this.bulkAccountId.value = accountId;
    if (accountId === null) return;
    const changed = this.files.value.filter(
      (f) =>
        !BULK_LOCKED.has(f.status) && f.ruleId === null && (f.accountId === null || f.fromBulk),
    );
    for (const file of changed) {
      file.accountId = accountId;
      file.fromBulk = true;
    }
    await Promise.all(changed.map((file) => parseFile(file, false)));
    this.sync();
  }

  /** Every ready file, one after another; one that fails does not stop the rest. */
  async importAll(after: () => Promise<void>): Promise<void> {
    if (this.importing.value) return;
    const eligible = [...this.importable.value];
    if (eligible.length === 0) {
      Notify.create({ type: 'warning', message: t('import.no_files_to_import') });
      return;
    }
    await this.run(eligible, false, after);
  }

  /** One file again, after the server said it had been imported before. */
  async importAgain(file: QueuedFile, after: () => Promise<void>): Promise<void> {
    if (this.importing.value) return;
    await this.run([file], true, after);
  }

  private async run(
    files: readonly QueuedFile[],
    allowReimport: boolean,
    after: () => Promise<void>,
  ): Promise<void> {
    this.importing.value = true;
    const choices = { pairingDays: this.preferences().pairingDays, allowReimport };
    try {
      for (const file of files) await importFile(file, choices);
    } finally {
      this.importing.value = false;
    }
    const last = this.files.value[this.files.value.length - 1];
    if (last !== undefined) this.lastSettings.value = carried(last);
    this.runFinished.value = true;
    this.stepChosen.value = false;
    this.sync(true);
    await after();
  }
}
