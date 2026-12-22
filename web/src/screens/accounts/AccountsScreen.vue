<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';
import AccountForm from './AccountForm.vue';
import AccountGroup from './AccountGroup.vue';
import { groupAccounts, type Account, type Grouping } from './accountGroups';

const accounts = useList(() =>
  api.GET('/api/v1/accounts/', { params: { query: { order: 'activity' } } }),
);
const institutions = useList(() => api.GET('/api/v1/institutions/'));
/** Not one without the other: a row names its institution. */
const ready = computed(() => accounts.items.value !== null && institutions.items.value !== null);
const failed = computed(() => accounts.failed.value || institutions.failed.value);
const institutionsById = computed(
  () => new Map((institutions.items.value ?? []).map((one) => [one.id, one])),
);

const store = useSessionStore();
const grouping = computed({
  get: () => store.current().accounts_group_by,
  set: (by: Grouping) => store.keep({ accounts_group_by: by }),
});
const folded = computed(() => new Set(store.current().accounts_collapsed));
const groups = computed(() =>
  groupAccounts(accounts.items.value ?? [], grouping.value, institutionsById.value),
);
const groupings = [
  { value: 'type', label: t('accounts.group_type') },
  { value: 'institution', label: t('accounts.group_institution') },
];

function fold(key: string, open: boolean): void {
  const keys = new Set(folded.value);
  if (open) keys.delete(key);
  else keys.add(key);
  store.keep({ accounts_collapsed: [...keys] });
}

/** The account a dialog is about; `null` in the form means a new one. */
const chosen = shallowRef<Account | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);

function openForm(account: Account | null): void {
  chosen.value = account;
  formOpen.value = true;
}

function askToDelete(account: Account): void {
  chosen.value = account;
  deleteOpen.value = true;
}

async function reload(): Promise<void> {
  await Promise.all([accounts.reload(), institutions.reload()]);
}

async function remove(): Promise<void> {
  if (chosen.value === null) return;
  const { response } = await api.DELETE('/api/v1/accounts/{account_id}', {
    params: { path: { account_id: chosen.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('accounts.deleted') });
  // Also after a refusal: the account may be gone already.
  await reload();
}
</script>

<template>
  <page-title :title="t('accounts.title')">
    <div class="accounts-actions">
      <span id="accounts-group-by" class="spa-text-body k-muted">{{ t('accounts.group_by') }}</span>
      <q-btn-toggle
        v-model="grouping"
        class="k-segment"
        :options="groupings"
        dense
        unelevated
        no-caps
        toggle-text-color="info"
        role="group"
        aria-labelledby="accounts-group-by"
      />
      <q-btn color="primary" icon="add" :label="t('accounts.add')" @click="openForm(null)" />
    </div>
  </page-title>
  <template v-if="ready">
    <account-group
      v-for="group in groups"
      :key="group.key"
      :group="group"
      :by-type="grouping === 'type'"
      :institutions="institutionsById"
      :model-value="!folded.has(group.key)"
      @update:model-value="(open) => fold(group.key, open)"
      @edit="openForm"
      @delete="askToDelete"
    />
    <p v-if="groups.length === 0" class="accounts-none spa-text-body k-muted">
      {{ t('accounts.no_accounts') }}
    </p>
  </template>
  <load-failed v-else-if="failed" @retry="reload" />
  <account-form
    v-model="formOpen"
    :account="chosen"
    :institutions="institutions.items.value ?? []"
    @changed="reload"
  />
  <confirm-dialog
    v-model="deleteOpen"
    wide
    :question="t('accounts.delete_confirm', { name: chosen?.name ?? '' })"
    @confirm="remove"
  />
</template>

<style scoped>
.accounts-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.accounts-none {
  margin: 32px 0 0;
}
</style>
