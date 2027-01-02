<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Signed-in browsers: sign out of every one of them, this one included. With
 * two-factor on it needs a fresh code, which `StepUpDialog` asks for; then the
 * page is left whole, for the sign-in page.
 */
import { ref } from 'vue';
import { api } from '../../../api/client';
import { holdForSignOut, leave } from '../../../browser';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import { t } from '../../../i18n';
import DataCard from '../data/DataCard.vue';
import StepUpDialog from '../StepUpDialog.vue';

const asking = ref(false);
const stepUp = ref<InstanceType<typeof StepUpDialog> | null>(null);

async function signOutEverywhere(): Promise<void> {
  const answer = await stepUp.value?.run((middleware) =>
    api.POST('/api/v1/session/sign-out-everywhere', { middleware }),
  );
  if (!answer?.response.ok) return;
  holdForSignOut(true);
  leave('/login');
}
</script>

<template>
  <data-card
    icon="devices"
    :title="t('settings.sessions_title')"
    :hint="t('settings.sessions_hint')"
    data-testid="sessions-section"
  >
    <div class="data-actions">
      <q-btn
        outline
        color="negative"
        icon="logout"
        :label="t('settings.sign_out_everywhere')"
        @click="asking = true"
      />
    </div>
    <confirm-dialog
      v-model="asking"
      :question="t('settings.sign_out_everywhere_confirm')"
      :action="{ label: t('settings.sign_out_everywhere'), icon: 'logout' }"
      @confirm="signOutEverywhere"
    />
    <step-up-dialog ref="stepUp" />
  </data-card>
</template>
