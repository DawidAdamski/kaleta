<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The owner's invitations. A new one answers with its link once: it is shown in a
 * dialog to pass on, and kept nowhere else, this page included, once that closes.
 */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { momentText } from './householdText';

type Household = components['schemas']['HouseholdResponse'];
type Created = components['schemas']['InvitationCreated'];

defineProps<{ household: Household }>();
const emit = defineEmits<{ changed: [] }>();

const email = ref('');
const shown = ref(true);
const { clear, errorProps } = useFieldErrors(['email'], shown);
const inviting = ref(false);
const created = ref<Created | null>(null);
const linkOpen = ref(false);

async function invite(): Promise<void> {
  if (inviting.value) return;
  inviting.value = true;
  clear();
  const { data } = await api.POST('/api/v1/household/invitations', {
    body: { email: email.value.trim() },
  });
  inviting.value = false;
  if (data === undefined) return;
  email.value = '';
  created.value = data;
  linkOpen.value = true;
  emit('changed');
}

async function copyLink(): Promise<void> {
  if (created.value === null) return;
  await navigator.clipboard.writeText(created.value.link);
  Notify.create({ type: 'positive', message: t('bugreport.copied') });
}

async function cancel(address: string): Promise<void> {
  await api.DELETE('/api/v1/household/invitations/{email}', {
    params: { path: { email: address } },
  });
  emit('changed');
}
</script>

<template>
  <section class="k-surface household-card" aria-labelledby="household-invite-title">
    <div class="household-card-head">
      <q-icon name="person_add" color="primary" size="20px" />
      <h3 id="household-invite-title" class="spa-text-heading k-heading">
        {{ t('household.invite_title') }}
      </h3>
    </div>
    <p class="spa-text-small k-muted">{{ t('household.invite_hint') }}</p>
    <form class="household-invite" novalidate @submit.prevent="invite">
      <q-input
        v-model="email"
        class="household-invite-field"
        type="email"
        autocomplete="off"
        :label="t('auth.email')"
        v-bind="errorProps('email')"
      />
      <q-btn
        unelevated
        no-caps
        color="primary"
        icon="send"
        type="submit"
        :loading="inviting"
        :label="t('household.invite')"
      />
    </form>
    <template v-if="household.invitations.length > 0">
      <h4 class="spa-text-body k-heading">{{ t('household.open_invitations') }}</h4>
      <ul class="household-invitations">
        <li v-for="invitation in household.invitations" :key="invitation.email">
          <div class="household-invitation-who">
            <span class="spa-text-body">{{ invitation.email }}</span>
            <span class="spa-text-small k-muted">
              {{ t('household.expires', { when: momentText(invitation.expires_at) }) }}
            </span>
          </div>
          <q-btn
            flat
            no-caps
            color="primary"
            :label="t('household.cancel_invitation')"
            @click="cancel(invitation.email)"
          />
        </li>
      </ul>
    </template>
  </section>

  <q-dialog v-model="linkOpen" @hide="created = null">
    <q-card class="household-dialog">
      <h2 class="spa-text-heading">
        {{ t('household.link_title', { email: created?.email ?? '' }) }}
      </h2>
      <p class="spa-text-body k-muted">{{ t('household.link_hint') }}</p>
      <div class="spa-text-small household-link" data-testid="invite-link">
        {{ created?.link ?? '' }}
      </div>
      <div class="spa-dialog-actions">
        <q-btn
          outline
          no-caps
          color="primary"
          icon="content_copy"
          :label="t('household.copy_link')"
          @click="copyLink"
        />
        <q-btn v-close-popup unelevated color="primary" :label="t('common.close')" />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.household-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.household-card p,
.household-card h3,
.household-card h4 {
  margin: 0;
}
.household-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.household-invite {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.household-invite-field {
  flex: 1;
  min-width: 12rem;
}
.household-invitations {
  margin: 0;
  padding: 0;
  list-style: none;
}
.household-invitations li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
}
.household-invitation-who {
  display: flex;
  flex-direction: column;
}
.household-dialog {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 520px;
  padding: 16px;
}
.household-dialog h2,
.household-dialog p {
  margin: 0;
}
.household-link {
  padding: 12px;
  border: 1px solid var(--k-border);
  border-radius: 6px;
  word-break: break-all;
  user-select: all;
}
</style>
