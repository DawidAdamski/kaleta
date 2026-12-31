<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Backups & clearing: download the backup or the ledger as CSV, restore from a
 * backup, or clear everything. The downloads are plain links to the API, so the
 * browser keeps the file under the name the server gives it. Whether a file is a
 * backup, and the word that clears, the API checks again.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api, sendFile } from '../../../api/client';
import FileField from '../../../components/FileField.vue';
import FormDialog from '../../../components/FormDialog.vue';
import { backupFile, clearConfirmation } from '../../../generated/shared';
import { t } from '../../../i18n';
import DataCard from './DataCard.vue';

const emit = defineEmits<{ cleared: [] }>();

const restoring = ref(false);
const backup = shallowRef<File | null>(null);
const clearing = ref(false);
const typed = ref('');
const confirmed = computed(() => typed.value.trim() === clearConfirmation);

async function restore(): Promise<boolean> {
  if (backup.value === null) return false;
  const { data } = await api.POST('/api/v1/backup/restore', { ...sendFile(backup.value) });
  if (data === undefined) return false;
  Notify.create({ type: 'positive', message: t('settings.restore_done', { total: data.total }) });
  // Everything the app has read is out of date now, the session's lists included.
  window.location.reload();
  return true;
}

async function clear(): Promise<boolean> {
  const { response } = await api.POST('/api/v1/data/clear', { body: { confirm: typed.value } });
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('settings.clear_done') });
  emit('cleared');
  return true;
}
</script>

<template>
  <data-card icon="backup" :title="t('settings.backup_title')" :hint="t('settings.backup_hint')">
    <div class="data-actions">
      <q-btn
        color="primary"
        icon="download"
        :label="t('settings.backup_export')"
        href="/api/v1/backup"
        download
      />
      <q-btn
        outline
        color="primary"
        icon="table_view"
        :label="t('settings.ledger_export')"
        href="/api/v1/transactions/export"
        download
      >
        <q-tooltip>{{ t('settings.ledger_export_hint') }}</q-tooltip>
      </q-btn>
      <q-btn
        outline
        color="negative"
        icon="upload"
        :label="t('settings.backup_restore')"
        @click="restoring = true"
      />
      <q-btn
        outline
        color="negative"
        icon="delete_forever"
        :label="t('settings.clear_btn')"
        @click="clearing = true"
      />
    </div>

    <form-dialog
      v-model="restoring"
      :title="t('settings.restore_title')"
      :width="480"
      :save="restore"
      :action="{ label: t('settings.restore_confirm'), disable: backup === null }"
      @reset="backup = null"
    >
      <p class="spa-text-body text-negative">{{ t('settings.restore_warning') }}</p>
      <file-field
        v-model="backup"
        :label="t('settings.restore_select_file')"
        :accepts="backupFile"
      />
    </form-dialog>

    <form-dialog
      v-model="clearing"
      :title="t('settings.clear_confirm_title')"
      :width="384"
      :save="clear"
      :action="{ label: t('settings.clear_btn'), icon: 'delete_forever', disable: !confirmed }"
      @reset="typed = ''"
    >
      <p class="spa-text-body text-negative">{{ t('settings.clear_confirm_body') }}</p>
      <q-input v-model="typed" autocomplete="off" :label="t('settings.clear_confirm_typebox')" />
    </form-dialog>
  </data-card>
</template>
