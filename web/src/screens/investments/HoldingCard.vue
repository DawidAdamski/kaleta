<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One holding: what it is, its figures today as the API computed them, and its
 * purchases, each of which can name the ledger row that paid for it.
 */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import {
  gainTone,
  KINDS,
  moneyText,
  percentText,
  plainNumber,
  signedMoneyText,
} from './investText';

type Holding = components['schemas']['HoldingSnapshotResponse'];

const props = defineProps<{ holding: Holding }>();
defineEmits<{
  price: [];
  purchase: [];
  archive: [];
  delete: [];
  link: [purchaseId: number];
  unlink: [purchaseId: number];
  deletePurchase: [purchaseId: number];
}>();

const kind = computed(() => {
  const known = KINDS.find((each) => each.value === props.holding.kind);
  return known === undefined ? props.holding.kind : t(known.key);
});

const figures = computed(() => {
  const h = props.holding;
  const gain = signedMoneyText(h.gain, h.currency);
  const pct =
    h.gain_pct === null || h.gain_pct === undefined ? '' : ` (${percentText(h.gain_pct)})`;
  return [
    { key: 'units', label: t('investments.units'), text: plainNumber(h.units), tone: 'k-ink' },
    {
      key: 'cost',
      label: t('investments.cost_basis'),
      text: moneyText(h.cost_basis, h.currency),
      tone: 'k-ink',
    },
    {
      key: 'price',
      label: t('investments.unit_price'),
      text: moneyText(h.unit_price, h.currency),
      tone: 'k-ink',
    },
    {
      key: 'value',
      label: t('investments.value'),
      text: moneyText(h.value, h.currency),
      tone: 'k-ink',
    },
    { key: 'gain', label: t('investments.gain'), text: gain + pct, tone: gainTone(h.gain) },
  ];
});

function purchaseLine(units: string, price: string): string {
  return t('investments.purchase_line', {
    units: plainNumber(units),
    price: moneyText(price, props.holding.currency),
  });
}
</script>

<template>
  <q-card class="k-surface holding" :data-testid="`holding-${holding.id}`">
    <div class="holding-head">
      <div class="holding-who">
        <span class="spa-text-subheading k-ink holding-name">{{ holding.name }}</span>
        <span v-if="holding.symbol" class="spa-text-small k-mono k-muted">{{
          holding.symbol
        }}</span>
        <span class="spa-text-small k-muted">{{ kind }}</span>
        <q-badge v-if="holding.archived" outline color="grey" :label="t('investments.archived')" />
      </div>
      <div class="holding-actions">
        <q-btn
          flat
          dense
          no-caps
          color="primary"
          icon="sell"
          class="spa-text-small"
          :label="t('investments.update_price')"
          :data-testid="`price-btn-${holding.id}`"
          @click="$emit('price')"
        />
        <q-btn
          flat
          dense
          no-caps
          color="primary"
          icon="add_shopping_cart"
          class="spa-text-small"
          :label="t('investments.add_purchase')"
          :data-testid="`purchase-btn-${holding.id}`"
          @click="$emit('purchase')"
        />
        <icon-button icon="more_vert" :name="t('common.actions')" :tooltip="false">
          <q-menu>
            <q-list>
              <q-item v-close-popup clickable @click="$emit('archive')">
                <q-item-section>{{
                  holding.archived ? t('investments.unarchive') : t('investments.archive')
                }}</q-item-section>
              </q-item>
              <q-item v-close-popup clickable @click="$emit('delete')">
                <q-item-section>{{ t('investments.delete_holding') }}</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </icon-button>
      </div>
    </div>

    <div class="holding-figures">
      <div v-for="figure in figures" :key="figure.key" class="holding-figure">
        <div class="spa-text-small k-muted">{{ figure.label }}</div>
        <div
          class="spa-text-body k-mono"
          :class="figure.tone"
          :data-testid="`${figure.key}-${holding.id}`"
        >
          {{ figure.text }}
        </div>
      </div>
    </div>

    <q-expansion-item
      dense
      :label="t('investments.purchases', { count: holding.purchases.length })"
    >
      <div
        v-for="purchase in holding.purchases"
        :key="purchase.id"
        class="holding-purchase"
        :data-purchase-id="purchase.id"
      >
        <span class="spa-text-small k-mono">{{ purchase.purchased_on }}</span>
        <span class="spa-text-body">{{ purchaseLine(purchase.units, purchase.unit_price) }}</span>
        <template v-if="purchase.transaction_id !== null && purchase.transaction_id !== undefined">
          <q-badge
            outline
            color="primary"
            :label="t('investments.contribution')"
            :data-testid="`contribution-${purchase.id}`"
          />
          <q-btn
            flat
            dense
            no-caps
            class="spa-text-small"
            :label="t('investments.unlink')"
            @click="$emit('unlink', purchase.id)"
          />
        </template>
        <q-btn
          v-else
          flat
          dense
          no-caps
          color="primary"
          icon="link"
          class="spa-text-small"
          :label="t('investments.link')"
          :data-testid="`link-${purchase.id}`"
          @click="$emit('link', purchase.id)"
        />
        <icon-button
          icon="delete"
          class="k-muted"
          :name="t('investments.delete_purchase')"
          @click="$emit('deletePurchase', purchase.id)"
        />
      </div>
    </q-expansion-item>
  </q-card>
</template>

<style scoped>
.holding {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 20px;
}
.holding-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.holding-who {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.holding-name {
  overflow-wrap: anywhere;
}
.holding-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
.holding-figures {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 24px;
}
@media (min-width: 640px) {
  .holding-figures {
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }
}
.holding-figure {
  min-width: 0;
  overflow-wrap: anywhere;
}
.holding-purchase {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 4px 16px;
}
</style>
