<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * API tokens: create one for a script, see when each was last used, revoke one.
 * A new token is shown once, in a dialog; the list never holds it. With two-factor
 * on, creating and revoking need a fresh code, which `StepUpDialog` asks for.
 */
import { Notify, type QTableColumn } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import DataTable from '../../../components/DataTable.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { apiTokenLabelMaxLength } from '../../../generated/shared';
import { t } from '../../../i18n';
import DataCard from '../data/DataCard.vue';
import StepUpDialog from '../StepUpDialog.vue';
import ApiTokenRow from './ApiTokenRow.vue';

type Token = components['schemas']['ApiTokenResponse'];

const { items: tokens, failed, reload } = useList(() => api.GET('/api/v1/auth/tokens'));
const stepUp = ref<InstanceType<typeof StepUpDialog> | null>(null);
const label = ref('');
const labelError = ref<string | null>(null);
const created = ref<string | null>(null);
const showing = computed({
  get: () => created.value !== null,
  set: (open: boolean) => {
    if (!open) created.value = null;
  },
});

const columns = computed<QTableColumn<Token>[]>(() => [
  { name: 'label', label: t('settings.security_col_label'), field: 'label', align: 'left' },
  {
    name: 'created',
    label: t('settings.security_col_created'),
    field: 'created_at',
    align: 'left',
  },
  {
    name: 'last_used',
    label: t('settings.security_col_last_used'),
    field: 'last_used_at',
    align: 'left',
  },
  { name: 'status', label: t('settings.security_col_status'), field: 'is_active', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right', sortable: false },
]);

const creating = ref(false);

/** A double click or a held Enter creates one token, not two with one of them unseen. */
async function create(): Promise<void> {
  if (creating.value) return;
  creating.value = true;
  try {
    await createOnce();
  } finally {
    creating.value = false;
  }
}

async function createOnce(): Promise<void> {
  labelError.value = null;
  const wanted = label.value.trim();
  if (wanted === '') {
    labelError.value = t('settings.security_token_label_required');
    return;
  }
  const answer = await stepUp.value?.run((middleware) =>
    api.POST('/api/v1/auth/tokens', { body: { label: wanted }, middleware }),
  );
  if (answer?.data === undefined) return;
  label.value = '';
  created.value = answer.data.token;
  Notify.create({ type: 'positive', message: t('settings.security_token_created') });
  await reload();
}

async function revoke(token: Token): Promise<void> {
  const answer = await stepUp.value?.run((middleware) =>
    api.DELETE('/api/v1/auth/tokens/{token_id}', {
      params: { path: { token_id: token.id } },
      middleware,
    }),
  );
  if (!answer?.response.ok) return;
  Notify.create({ type: 'positive', message: t('settings.security_token_revoked') });
  await reload();
}

async function copy(): Promise<void> {
  if (created.value === null) return;
  await navigator.clipboard.writeText(created.value);
  Notify.create({ type: 'positive', message: t('bugreport.copied') });
}
</script>

<template>
  <data-card
    icon="vpn_key"
    :title="t('settings.security_api_tokens')"
    :hint="t('settings.security_api_tokens_hint')"
    data-testid="api-tokens-section"
  >
    <form class="spa-row token-form" novalidate @submit.prevent="create">
      <q-input
        v-model="label"
        class="token-label"
        :maxlength="apiTokenLabelMaxLength"
        :label="t('settings.security_token_label')"
        :placeholder="t('settings.security_token_label_placeholder')"
        :error="labelError !== null ? true : null"
        :error-message="labelError ?? ''"
      />
      <q-btn
        type="submit"
        color="primary"
        icon="add"
        :loading="creating"
        :label="t('settings.security_create_token')"
      />
    </form>

    <data-table v-if="tokens !== null && tokens.length > 0" :rows="tokens" :columns="columns">
      <template #row="{ row }">
        <api-token-row :token="row" @revoke="revoke(row)" />
      </template>
    </data-table>
    <p v-else-if="tokens !== null" class="spa-text-body k-muted">
      {{ t('settings.security_no_tokens') }}
    </p>
    <load-failed v-else-if="failed" @retry="reload" />

    <q-dialog v-model="showing" :aria-label="t('settings.security_token_created_title')">
      <q-card class="spa-form-card token-card">
        <h2 class="spa-text-heading">{{ t('settings.security_token_created_title') }}</h2>
        <p class="spa-text-small k-muted">{{ t('settings.security_token_created_hint') }}</p>
        <q-input
          :model-value="created ?? ''"
          readonly
          :label="t('settings.security_token_value')"
          data-testid="api-token-value"
        />
        <div class="spa-dialog-actions">
          <q-btn
            outline
            color="primary"
            icon="content_copy"
            :label="t('settings.security_copy_token')"
            @click="copy"
          />
          <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
        </div>
      </q-card>
    </q-dialog>
    <step-up-dialog ref="stepUp" />
  </data-card>
</template>

<style scoped>
.token-form {
  align-items: flex-start;
  gap: 12px;
}
.token-label {
  flex: 1;
  max-width: 420px;
}
.token-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 520px;
  padding: 16px;
}
.token-card p {
  margin: 0;
}
</style>
