<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The data passphrase: whether a recovery code exists, change the passphrase,
 * replace the recovery code, lock this browser now. Shown only while the instance
 * encrypts (`GET /session/keys`).
 *
 * A wrong passphrase stands at its field, as the API names it; too many wrong ones
 * are a toast with the seconds left. The page checks that the new passphrase is long
 * enough and typed the same twice; the API checks the length again, and that it is
 * not the login password.
 */
import { Notify } from 'quasar';
import { reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { unlockUrl } from '../../../api/session';
import { leave } from '../../../browser';
import { claimedByForm, useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import { t } from '../../../i18n';
import DataCard from '../data/DataCard.vue';
import { newPassphraseProblem } from './passphraseForm';
import RecoveryCodeDialog from './RecoveryCodeDialog.vue';

const { value: keys, failed, reload } = useAnswer(() => api.GET('/api/v1/session/keys'));

const changing = ref(false);
const change = reactive({ current: '', next: '', confirm: '' });
const changeErrors = useFieldErrors(
  ['current_passphrase', 'new_passphrase', 'confirm_passphrase'],
  changing,
);

const replacing = ref(false);
const passphrase = ref('');
const replaceErrors = useFieldErrors(['passphrase'], replacing);
const recoveryCode = ref<string | null>(null);

// A closed dialog keeps no passphrase in this tab's memory, however it closed.
watch(changing, (open) => {
  if (!open) Object.assign(change, { current: '', next: '', confirm: '' });
});
watch(replacing, (open) => {
  if (!open) passphrase.value = '';
});

function resetChange(): void {
  changeErrors.clear();
  Object.assign(change, { current: '', next: '', confirm: '' });
}

async function saveChange(): Promise<boolean> {
  changeErrors.clear();
  const problem = newPassphraseProblem(change.next, change.confirm);
  if (problem !== null) {
    claimedByForm(problem.field, t(problem.key, problem.params));
    return false;
  }
  const { response } = await api.POST('/api/v1/session/passphrase', {
    body: { current_passphrase: change.current, new_passphrase: change.next },
  });
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('settings.passphrase_changed') });
  return true;
}

function resetReplace(): void {
  replaceErrors.clear();
  passphrase.value = '';
}

async function replaceCode(): Promise<boolean> {
  replaceErrors.clear();
  const { data } = await api.POST('/api/v1/session/recovery-code', {
    body: { passphrase: passphrase.value },
  });
  if (data === undefined) return false;
  passphrase.value = '';
  recoveryCode.value = data.recovery_code;
  await reload();
  return true;
}

async function lockNow(): Promise<void> {
  const { response } = await api.POST('/api/v1/session/lock');
  if (response.ok) leave(unlockUrl('/settings/security'));
}
</script>

<template>
  <data-card
    v-if="keys?.encryption"
    icon="key"
    :title="t('settings.passphrase_title')"
    :hint="t('settings.passphrase_hint')"
    data-testid="passphrase-section"
  >
    <div class="spa-row">
      <q-icon
        :name="keys.has_recovery ? 'verified_user' : 'gpp_maybe'"
        :color="keys.has_recovery ? 'positive' : 'warning'"
        size="20px"
      />
      <span class="spa-text-body">
        {{
          t(
            keys.has_recovery
              ? 'settings.passphrase_recovery_set'
              : 'settings.passphrase_recovery_missing',
          )
        }}
      </span>
    </div>
    <div class="data-actions">
      <q-btn
        outline
        color="primary"
        icon="password"
        :label="t('settings.passphrase_change')"
        @click="changing = true"
      />
      <q-btn
        outline
        color="primary"
        icon="restart_alt"
        :label="t('settings.passphrase_new_recovery')"
        @click="replacing = true"
      />
      <q-btn
        flat
        color="negative"
        icon="lock"
        :label="t('settings.passphrase_lock_now')"
        @click="lockNow"
      />
    </div>

    <form-dialog
      v-model="changing"
      :title="t('settings.passphrase_change')"
      :width="400"
      :save="saveChange"
      @reset="resetChange"
    >
      <q-input
        v-model="change.current"
        type="password"
        autocomplete="current-password"
        :label="t('settings.passphrase_current')"
        v-bind="changeErrors.errorProps('current_passphrase')"
      />
      <q-input
        v-model="change.next"
        type="password"
        autocomplete="new-password"
        :label="t('unlock.new_passphrase')"
        v-bind="changeErrors.errorProps('new_passphrase')"
      />
      <q-input
        v-model="change.confirm"
        type="password"
        autocomplete="new-password"
        :label="t('unlock.confirm_passphrase')"
        v-bind="changeErrors.errorProps('confirm_passphrase')"
      />
    </form-dialog>

    <form-dialog
      v-model="replacing"
      :title="t('settings.passphrase_new_recovery')"
      :width="440"
      :save="replaceCode"
      :action="{ label: t('settings.passphrase_new_recovery') }"
      @reset="resetReplace"
    >
      <p class="spa-text-small k-muted">{{ t('settings.passphrase_new_recovery_hint') }}</p>
      <q-input
        v-model="passphrase"
        type="password"
        autocomplete="current-password"
        :label="t('unlock.passphrase')"
        v-bind="replaceErrors.errorProps('passphrase')"
      />
    </form-dialog>

    <recovery-code-dialog v-model="recoveryCode" />
  </data-card>
  <load-failed v-else-if="failed" @retry="reload" />
</template>
