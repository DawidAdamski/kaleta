<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The table row under an open payee: its spellings, each changed where it stands. */
import { Notify } from 'quasar';
import { api } from '../../api/client';
import { onRefusal } from '../../api/session';
import IconButton from '../../components/IconButton.vue';
import InlineEdit from '../../components/InlineEdit.vue';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';

const props = defineProps<{ payee: components['schemas']['PayeeListItemResponse'] }>();
const emit = defineEmits<{
  changed: [];
  /** The only spelling cannot go on its own: the payee has to go with it. */
  last: [];
}>();

function done(response: Response, message: MessageKey): boolean {
  if (response.ok) Notify.create({ type: 'positive', message: t(message) });
  // 404: the payee or the spelling is gone already. The list has to show it.
  const over = response.ok || response.status === 404;
  if (over) emit('changed');
  return over;
}

async function add(pattern: string): Promise<boolean> {
  const { response } = await api.POST('/api/v1/payees/{payee_id}/identities', {
    params: { path: { payee_id: props.payee.id } },
    body: { pattern, case_sensitive: false },
  });
  return done(response, 'payees.identity_added');
}

async function change(identityId: number, pattern: string): Promise<boolean> {
  const { response } = await api.PUT('/api/v1/payees/{payee_id}/identities/{identity_id}', {
    params: { path: { payee_id: props.payee.id, identity_id: identityId } },
    body: { pattern },
  });
  return done(response, 'payees.identity_updated');
}

async function remove(identityId: number): Promise<void> {
  const { response } = await api.DELETE('/api/v1/payees/{payee_id}/identities/{identity_id}', {
    params: { path: { payee_id: props.payee.id, identity_id: identityId } },
    middleware: [onRefusal('last_identity', () => emit('last'))],
  });
  done(response, 'payees.identity_deleted');
}
</script>

<template>
  <q-tr data-identity-panel>
    <q-td colspan="100%">
      <div class="column q-gutter-xs q-py-xs q-pl-xl">
        <div
          v-for="identity in payee.identities"
          :key="identity.id"
          class="row items-center no-wrap q-gutter-sm"
          data-identity
        >
          <button type="button" class="k-plain-button" data-identity-pattern>
            <span class="identity-pattern">{{ identity.pattern }}</span>
            <inline-edit
              field="pattern"
              :label="t('payees.identity_new_label')"
              :maxlength="200"
              :value="identity.pattern"
              :save="(pattern) => change(identity.id, pattern)"
            />
          </button>
          <icon-button
            icon="close"
            size="sm"
            color="negative"
            :name="t('common.remove')"
            :tooltip="false"
            data-identity-delete
            @click="remove(identity.id)"
          />
        </div>
        <div>
          <q-btn
            flat
            dense
            no-caps
            size="sm"
            icon="add"
            color="primary"
            :label="t('payees.identity_add')"
            data-identity-add
          >
            <inline-edit
              field="pattern"
              show-label
              :label="t('payees.identity_new_label')"
              :maxlength="200"
              :save="add"
            />
          </q-btn>
        </div>
      </div>
    </q-td>
  </q-tr>
</template>

<style scoped>
.identity-pattern {
  font-size: 14px;
  line-height: 20px;
}
</style>
