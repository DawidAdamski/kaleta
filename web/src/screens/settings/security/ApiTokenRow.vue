<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { timestampText } from '../history/historyText';

defineProps<{ token: components['schemas']['ApiTokenResponse'] }>();
defineEmits<{ revoke: [] }>();
</script>

<template>
  <q-tr :class="{ 'token-revoked': !token.is_active }" :data-testid="`api-token-${token.id}`">
    <q-td class="text-left">{{ token.label }}</q-td>
    <q-td class="text-left token-time">{{ timestampText(token.created_at) }}</q-td>
    <q-td class="text-left token-time">
      {{
        token.last_used_at ? timestampText(token.last_used_at) : t('settings.security_never_used')
      }}
    </q-td>
    <q-td class="text-left">
      {{
        t(token.is_active ? 'settings.security_status_active' : 'settings.security_status_revoked')
      }}
    </q-td>
    <q-td auto-width class="text-right">
      <q-btn
        v-if="token.is_active"
        flat
        dense
        round
        size="sm"
        color="negative"
        icon="block"
        :aria-label="t('settings.security_token_revoke')"
        @click="$emit('revoke')"
      />
    </q-td>
  </q-tr>
</template>

<style scoped>
.token-revoked {
  opacity: 0.5;
}
.token-time {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
