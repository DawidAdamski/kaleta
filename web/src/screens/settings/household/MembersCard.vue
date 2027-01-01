<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Everyone in the household, with their key's fingerprint, and the owner's buttons.
 *
 * Which buttons a row has is the server's answer (`actions`), not a rule of this
 * file. Approving asks for the data passphrase and sends the fingerprint shown, so
 * a key replaced meanwhile is refused. Removing re-keys by default, inside the
 * request: the button waits, however long that takes. Handing over needs a fresh
 * code (`../StepUpDialog.vue`).
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { useSessionStore } from '../../../stores/session';
import StepUpDialog from '../StepUpDialog.vue';
import { dayText } from './householdText';

type Household = components['schemas']['HouseholdResponse'];
type Member = components['schemas']['HouseholdMemberResponse'];

defineProps<{ household: Household }>();
const emit = defineEmits<{ changed: [] }>();

const store = useSessionStore();
/** Whether data is encrypted: approving then asks for the passphrase, removing may re-key. */
const encryption = computed(() => store.current().encryption);
const maxMembers = computed(() => store.current().household_max_members);

const stepUp = ref<InstanceType<typeof StepUpDialog> | null>(null);

/** The member a dialog is about. */
const target = ref<Member | null>(null);

// ── Approve ──────────────────────────────────────────────────────────────────

const approveOpen = ref(false);
const approveForm = reactive({ passphrase: '' });
const approveErrors = useFieldErrors(['passphrase'], approveOpen);
// Closed any way, the passphrase goes: it is not kept for the next dialog.
watch(approveOpen, (now) => {
  if (!now) approveForm.passphrase = '';
});

function startApprove(member: Member): void {
  target.value = member;
  approveOpen.value = true;
}

async function approve(): Promise<boolean> {
  const member = target.value;
  if (member === null) return true;
  approveErrors.clear();
  const { response } = await api.POST('/api/v1/household/members/{member_id}/approve', {
    params: { path: { member_id: member.member_id } },
    body: {
      passphrase: encryption.value ? approveForm.passphrase : '',
      fingerprint: member.fingerprint,
    },
  });
  approveForm.passphrase = '';
  if (response.status === 409) {
    // The member's key changed, or they are no longer waiting: the toast says which,
    // and the list shows them as they are now, with a fingerprint to compare afresh.
    emit('changed');
    return true;
  }
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('household.approved', { email: member.email }) });
  emit('changed');
  return true;
}

// ── Decline and hand over ────────────────────────────────────────────────────

const declineOpen = ref(false);
const ownerOpen = ref(false);

function startDecline(member: Member): void {
  target.value = member;
  declineOpen.value = true;
}

function startHandOver(member: Member): void {
  target.value = member;
  ownerOpen.value = true;
}

async function decline(): Promise<void> {
  const member = target.value;
  if (member === null) return;
  await api.POST('/api/v1/household/members/{member_id}/decline', {
    params: { path: { member_id: member.member_id } },
  });
  emit('changed');
}

async function handOver(): Promise<void> {
  const member = target.value;
  if (member === null) return;
  const answer = await stepUp.value?.run((middleware) =>
    api.POST('/api/v1/household/members/{member_id}/owner', {
      params: { path: { member_id: member.member_id } },
      middleware,
    }),
  );
  if (!answer?.response.ok) return;
  Notify.create({
    type: 'positive',
    message: t('household.owner_changed', { email: member.email }),
  });
  emit('changed');
}

// ── Remove ───────────────────────────────────────────────────────────────────

const removeOpen = ref(false);
const rekey = ref(true);
const removing = ref(false);

function startRemove(member: Member): void {
  target.value = member;
  rekey.value = true;
  removeOpen.value = true;
}

async function remove(): Promise<void> {
  const member = target.value;
  if (member === null || removing.value) return;
  removing.value = true;
  const { response } = await api.DELETE('/api/v1/household/members/{member_id}', {
    params: {
      path: { member_id: member.member_id },
      query: { rekey: encryption.value ? rekey.value : false },
    },
  });
  removing.value = false;
  // Also after a refusal: the member may have left or been removed meanwhile.
  emit('changed');
  if (!response.ok) return;
  removeOpen.value = false;
  Notify.create({ type: 'positive', message: t('household.removed', { email: member.email }) });
}
</script>

<template>
  <section class="k-surface household-card" aria-labelledby="household-members-title">
    <div class="household-card-head">
      <q-icon name="group" color="primary" size="20px" />
      <h3 id="household-members-title" class="spa-text-heading k-heading">
        {{ t('household.members_title') }}
      </h3>
    </div>
    <p class="spa-text-small k-muted">
      {{ t('household.members_hint', { count: maxMembers }) }}
    </p>
    <ul class="household-members">
      <li
        v-for="member in household.members"
        :key="member.member_id"
        class="household-member"
        :data-testid="`member-${member.email}`"
      >
        <div class="household-member-who">
          <div class="household-member-name">
            <span class="spa-text-body">{{ member.display_name }}</span>
            <q-badge
              :color="member.role === 'owner' ? 'primary' : 'grey-6'"
              :label="t(member.role === 'owner' ? 'household.role_owner' : 'household.role_member')"
            />
            <q-badge
              v-if="member.status === 'pending'"
              color="warning"
              :label="t('household.status_pending')"
            />
            <span v-if="member.is_me" class="spa-text-small k-muted">{{ t('household.you') }}</span>
          </div>
          <span class="spa-text-small k-muted">{{ member.email }}</span>
          <span v-if="member.joined_at !== null" class="spa-text-small k-muted">
            {{ t('household.joined', { date: dayText(member.joined_at) }) }}
          </span>
          <span
            v-if="member.fingerprint !== null"
            class="spa-text-small household-fingerprint"
            :data-testid="`fingerprint-${member.email}`"
            >{{ member.fingerprint }}</span
          >
          <span
            v-else-if="member.status === 'pending' && encryption"
            class="spa-text-small k-muted"
          >
            {{ t('household.no_passphrase_yet') }}
          </span>
        </div>
        <div v-if="member.actions.length > 0" class="household-actions">
          <q-btn
            v-if="member.actions.includes('approve')"
            unelevated
            no-caps
            color="primary"
            icon="how_to_reg"
            :label="t('household.approve')"
            @click="startApprove(member)"
          />
          <q-btn
            v-if="member.actions.includes('decline')"
            flat
            no-caps
            color="primary"
            :label="t('household.decline')"
            @click="startDecline(member)"
          />
          <q-btn
            v-if="member.actions.includes('make_owner')"
            outline
            no-caps
            color="primary"
            :label="t('household.make_owner')"
            @click="startHandOver(member)"
          />
          <q-btn
            v-if="member.actions.includes('remove')"
            flat
            no-caps
            color="negative"
            :label="t('household.remove')"
            @click="startRemove(member)"
          />
        </div>
      </li>
    </ul>
  </section>

  <form-dialog
    v-model="approveOpen"
    :width="440"
    :title="t('household.approve_title', { email: target?.email ?? '' })"
    :save="approve"
    :action="{ label: t('household.approve') }"
    @reset="
      approveErrors.clear();
      approveForm.passphrase = '';
    "
  >
    <template v-if="encryption">
      <p class="spa-text-small k-muted">
        {{ t('household.approve_compare', { email: target?.email ?? '' }) }}
      </p>
      <div class="spa-text-small household-fingerprint household-fingerprint--boxed">
        {{ target?.fingerprint ?? '' }}
      </div>
      <q-input
        v-model="approveForm.passphrase"
        type="password"
        autocomplete="current-password"
        :label="t('unlock.passphrase')"
        v-bind="approveErrors.errorProps('passphrase')"
      />
    </template>
  </form-dialog>

  <confirm-dialog
    v-model="declineOpen"
    :title="t('household.decline_title', { email: target?.email ?? '' })"
    :question="t('household.decline_hint')"
    wide
    :action="{ label: t('household.decline'), icon: 'person_remove' }"
    @confirm="decline"
  />

  <confirm-dialog
    v-model="ownerOpen"
    :title="t('household.make_owner_title', { email: target?.email ?? '' })"
    :question="t('household.make_owner_hint')"
    wide
    :action="{ label: t('household.make_owner'), icon: 'key' }"
    @confirm="handOver"
  />

  <q-dialog v-model="removeOpen" :persistent="removing">
    <q-card class="household-dialog">
      <h2 class="spa-text-heading">
        {{ t('household.remove_title', { email: target?.email ?? '' }) }}
      </h2>
      <p class="spa-text-body k-muted">{{ t('household.remove_hint') }}</p>
      <template v-if="encryption">
        <q-toggle v-model="rekey" :disable="removing" :label="t('household.remove_rekey')" />
        <p class="spa-text-small k-muted">{{ t('household.remove_rekey_hint') }}</p>
      </template>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :disable="removing" :label="t('common.cancel')" />
        <q-btn
          color="negative"
          icon="person_remove"
          :loading="removing"
          :label="t('household.remove')"
          @click="remove"
        />
      </div>
    </q-card>
  </q-dialog>

  <step-up-dialog ref="stepUp" />
</template>

<style scoped>
.household-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.household-card p {
  margin: 0;
}
.household-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.household-card-head h3 {
  margin: 0;
}
.household-members {
  margin: 0;
  padding: 0;
  list-style: none;
}
.household-member {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--k-hairline);
}
.household-member-who {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.household-member-name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.household-fingerprint {
  word-break: break-all;
}
.household-fingerprint--boxed {
  padding: 12px;
  border: 1px solid var(--k-border);
  border-radius: 6px;
  user-select: all;
}
.household-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.household-dialog {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 440px;
  padding: 16px;
}
.household-dialog h2,
.household-dialog p {
  margin: 0;
}
</style>
