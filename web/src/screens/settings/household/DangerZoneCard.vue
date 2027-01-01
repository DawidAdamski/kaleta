<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Danger zone: the owner deletes the account, for good. Only the account's
 * active owner sees it (`GET /account/deletion`), read again whenever the
 * household changes and when the dialog opens, so that a hand-over or a member
 * who came or went shows. One dialog in two steps: first everyone who loses
 * access, then the data passphrase. With two-factor on, `StepUpDialog` asks for a
 * code too. A right passphrase deletes the account and this browser is signed
 * out; the passphrase is forgotten whenever the dialog closes.
 */
import { Notify } from 'quasar';
import { reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { holdForSignOut, leave } from '../../../browser';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import StepUpDialog from '../StepUpDialog.vue';

const props = defineProps<{ household: components['schemas']['HouseholdResponse'] | null }>();

const { value: deletion, reload } = useAnswer(() => api.GET('/api/v1/account/deletion'));
watch(
  () => props.household,
  () => void reload(),
);

const stepUp = ref<InstanceType<typeof StepUpDialog> | null>(null);
const open = ref(false);
const step = ref<'members' | 'passphrase'>('members');
const form = reactive({ passphrase: '' });
const errors = useFieldErrors(['passphrase'], open);
// Closed any way, the passphrase goes: it is not kept for the next opening.
watch(open, (now) => {
  if (!now) form.passphrase = '';
});

/** The list of who loses access is read afresh; a member who is no longer the owner gets none. */
async function start(): Promise<void> {
  await reload();
  if (deletion.value?.allowed) open.value = true;
}

function reset(): void {
  step.value = 'members';
  form.passphrase = '';
  errors.clear();
}

/** The first step only moves on; the second deletes. `FormDialog` sends one at a time. */
async function submit(): Promise<boolean> {
  if (step.value === 'members') {
    step.value = 'passphrase';
    return false;
  }
  errors.clear();
  const passphrase = form.passphrase;
  const answer = await stepUp.value?.run((middleware) =>
    api.POST('/api/v1/account/delete', { body: { passphrase }, middleware }),
  );
  form.passphrase = '';
  // A refusal has been shown, or sent the member on (401 to /login, 423 to /unlock).
  if (!answer?.response.ok) return false;
  // As a sign-out: from here the page is left whole, and only for /login.
  holdForSignOut(true);
  Notify.create({ type: 'positive', message: t('settings.delete_account_done') });
  leave('/login');
  return true;
}
</script>

<template>
  <section
    v-if="deletion?.allowed"
    class="k-surface danger-card"
    aria-labelledby="danger-zone-title"
    data-testid="danger-zone"
  >
    <div class="danger-card-head">
      <q-icon name="person_remove" color="negative" size="20px" />
      <h3 id="danger-zone-title" class="spa-text-heading k-heading">
        {{ t('settings.delete_account_title') }}
      </h3>
    </div>
    <p class="spa-text-small k-muted">{{ t('settings.delete_account_hint') }}</p>
    <div>
      <q-btn
        outline
        no-caps
        color="negative"
        icon="delete_forever"
        :label="t('settings.delete_account_btn')"
        @click="start"
      />
    </div>
  </section>
  <step-up-dialog ref="stepUp" />

  <form-dialog
    v-model="open"
    :width="440"
    :title="t('settings.delete_account_confirm_title')"
    :save="submit"
    :action="
      step === 'members'
        ? { label: t('settings.delete_account_continue') }
        : {
            label: t('settings.delete_account_final_btn'),
            icon: 'delete_forever',
            disable: form.passphrase === '',
          }
    "
    @reset="reset"
  >
    <template v-if="step === 'members'">
      <p class="spa-text-small danger-warning">{{ t('settings.delete_account_confirm_body') }}</p>
      <ul class="danger-members" data-testid="delete-account-members">
        <li v-for="member in deletion?.members ?? []" :key="member.email" class="spa-text-small">
          {{ member.email }} ·
          {{
            member.role === 'owner'
              ? t('settings.delete_account_role_owner')
              : t('settings.delete_account_role_member')
          }}
        </li>
      </ul>
    </template>
    <template v-else>
      <p class="spa-text-small k-muted">{{ t('settings.delete_account_passphrase_body') }}</p>
      <q-input
        v-model="form.passphrase"
        type="password"
        autocomplete="current-password"
        autofocus
        :label="t('unlock.passphrase')"
        v-bind="errors.errorProps('passphrase')"
      />
    </template>
  </form-dialog>
</template>

<style scoped>
.danger-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.danger-card p {
  margin: 0;
}
.danger-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.danger-card-head h3 {
  margin: 0;
}
.danger-warning {
  margin: 0;
  color: var(--q-negative);
}
.danger-members {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding-left: 1.25rem;
}
</style>
