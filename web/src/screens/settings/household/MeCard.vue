<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The signed-in member's own part: the name the household sees, and leaving.
 * Leaving re-keys the household behind them and signs this browser out; the
 * owner hands the household over first.
 */
import { Notify } from 'quasar';
import { ref, watch } from 'vue';
import { api } from '../../../api/client';
import { holdForSignOut, leave as leavePage } from '../../../browser';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Household = components['schemas']['HouseholdResponse'];

const props = defineProps<{ household: Household }>();
const emit = defineEmits<{ changed: [] }>();

function myName(): string {
  return props.household.members.find((member) => member.is_me)?.display_name ?? '';
}

const name = ref(myName());
watch(
  () => props.household,
  () => (name.value = myName()),
);
const shown = ref(true);
const { clear, errorProps } = useFieldErrors(['display_name'], shown);
const saving = ref(false);
const leaveOpen = ref(false);
const leaving = ref(false);

async function saveName(): Promise<void> {
  if (saving.value) return;
  saving.value = true;
  clear();
  const { response } = await api.PUT('/api/v1/household/me', {
    body: { display_name: name.value },
  });
  saving.value = false;
  if (!response.ok) return;
  Notify.create({ type: 'positive', message: t('household.name_saved') });
  emit('changed');
}

async function leaveHousehold(): Promise<void> {
  leaving.value = true;
  const { response } = await api.POST('/api/v1/household/leave');
  leaving.value = false;
  // A refusal has been shown, or sent the member on (401 to /login, 423 to /unlock).
  if (!response.ok) return;
  // As a sign-out: from here the page is left whole, and only for /login.
  holdForSignOut(true);
  leavePage('/login');
}
</script>

<template>
  <section class="k-surface household-card" aria-labelledby="household-me-title">
    <div class="household-card-head">
      <q-icon name="badge" color="primary" size="20px" />
      <h3 id="household-me-title" class="spa-text-heading k-heading">
        {{ t('household.me_title') }}
      </h3>
    </div>
    <form class="household-name" novalidate @submit.prevent="saveName">
      <q-input
        v-model="name"
        class="household-name-field"
        autocomplete="name"
        :label="t('household.display_name')"
        v-bind="errorProps('display_name')"
      />
      <q-btn
        outline
        no-caps
        color="primary"
        type="submit"
        :loading="saving"
        :label="t('common.save')"
      />
    </form>
    <div>
      <q-btn
        v-if="household.can_leave"
        flat
        no-caps
        color="negative"
        icon="logout"
        :loading="leaving"
        :label="t('household.leave')"
        @click="leaveOpen = true"
      />
      <p v-else class="spa-text-small k-muted">{{ t('household.owner_cannot_leave') }}</p>
    </div>
  </section>
  <confirm-dialog
    v-model="leaveOpen"
    :title="t('household.leave_title')"
    :question="t('household.leave_hint')"
    wide
    :action="{ label: t('household.leave'), icon: 'logout' }"
    @confirm="leaveHousehold"
  />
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
.household-name {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.household-name-field {
  flex: 1;
  min-width: 12rem;
}
</style>
