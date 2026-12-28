<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One loan: the person, the dates, what is left and its repayments. What is left
 * and what was repaid are the API's; nothing is added up here.
 */
import { computed } from 'vue';
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { dateText, notesPreview } from './loansText';

type Loan = components['schemas']['PersonalLoanWithRepayments'];
type Repayment = components['schemas']['RepaymentResponse'];

const props = defineProps<{ loan: Loan; focused: boolean }>();
const repayments = computed(() => props.loan.repayments ?? []);
defineEmits<{ edit: []; repay: []; delete: []; deleteRepayment: [repayment: Repayment] }>();

const lent = computed(() => props.loan.direction === 'outgoing');
const settled = computed(() => props.loan.status === 'settled');
/** Money lent is owed to you; borrowed money is owed by you. */
const tone = computed(() => (lent.value ? 'k-amount--in' : 'k-amount--out'));
/** A repayment of money lent comes in, so it takes the other colour. */
const repaymentTone = computed(() => (lent.value ? 'k-amount--out' : 'k-amount--in'));

const subtitle = computed(() => {
  const loan = props.loan;
  const parts = [t('personal_loans.row_opened', { date: dateText(loan.opened_at) })];
  if (settled.value && loan.settled_at) {
    parts.push(t('personal_loans.row_settled', { date: dateText(loan.settled_at) }));
  } else if (loan.due_at) {
    parts.push(t('personal_loans.row_due', { date: dateText(loan.due_at) }));
  }
  if (loan.transaction_id !== null && loan.transaction_id !== undefined) {
    parts.push(t('personal_loans.row_linked', { id: loan.transaction_id }));
  }
  if (loan.notes) parts.push(notesPreview(loan.notes));
  return parts.join(' · ');
});

function amountWith(amount: string): { amount: string; currency: string } {
  return { amount: figuresText(amount), currency: props.loan.currency };
}
</script>

<template>
  <div
    class="loan"
    :class="{ 'loan--settled': settled, 'loan--focused': focused }"
    :data-loan-id="loan.id"
  >
    <div class="loan-head">
      <q-icon
        :name="lent ? 'arrow_outward' : 'arrow_downward'"
        size="1.2rem"
        class="loan-icon"
        :class="tone"
      />
      <div class="loan-who">
        <div class="spa-text-subheading k-ink loan-name">{{ loan.counterparty_name }}</div>
        <div class="spa-text-small k-muted">{{ subtitle }}</div>
      </div>
      <div class="loan-figures">
        <template v-if="settled">
          <div class="spa-text-body k-muted">
            {{ t('personal_loans.row_principal', amountWith(loan.principal)) }}
          </div>
        </template>
        <template v-else>
          <div class="spa-text-subheading spa-strong k-mono" :class="tone">
            {{ t('personal_loans.row_remaining', amountWith(loan.remaining)) }}
          </div>
          <div class="spa-text-small k-muted">
            {{ t('personal_loans.row_principal', amountWith(loan.principal)) }}
          </div>
        </template>
      </div>
      <div class="loan-actions">
        <icon-button icon="edit" :name="t('personal_loans.action_edit')" @click="$emit('edit')" />
        <icon-button
          v-if="!settled"
          icon="payments"
          class="k-accent-text"
          :name="t('personal_loans.action_repayment')"
          @click="$emit('repay')"
        />
        <icon-button
          icon="delete"
          class="loan-delete"
          :name="t('personal_loans.action_delete')"
          @click="$emit('delete')"
        />
      </div>
    </div>
    <div v-if="repayments.length > 0" class="loan-repayments">
      <div class="spa-text-small k-muted loan-repayments-title">
        {{ t('personal_loans.repayments_heading') }}
      </div>
      <div v-for="repayment in repayments" :key="repayment.id" class="loan-repayment">
        <span class="spa-text-small k-muted loan-repayment-date">{{
          dateText(repayment.date)
        }}</span>
        <span class="spa-text-body loan-repayment-note">{{ repayment.note ?? '' }}</span>
        <q-badge
          v-if="
            repayment.linked_transaction_id !== null &&
            repayment.linked_transaction_id !== undefined
          "
          outline
          rounded
          color="grey-6"
          :label="t('personal_loans.repayment_linked', { id: repayment.linked_transaction_id })"
        />
        <span class="spa-text-body k-mono loan-repayment-amount" :class="repaymentTone"
          >-{{ figuresText(repayment.amount) }} {{ loan.currency }}</span
        >
        <icon-button
          icon="close"
          :name="t('personal_loans.repayment_delete')"
          @click="$emit('deleteRepayment', repayment)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.loan {
  padding: 12px;
  margin-top: 12px;
  border: 1px solid var(--k-hairline);
  border-radius: 4px;
  transition: box-shadow 0.3s;
}
.loan--settled {
  opacity: 0.75;
}
.loan--focused {
  border-color: var(--k-accent);
  box-shadow: 0 0 0 2px var(--k-accent-soft);
}
.loan-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.loan-who {
  flex: 1;
  min-width: 0;
}
.loan-name {
  overflow-wrap: anywhere;
}
.loan-figures {
  text-align: right;
}
.loan-actions {
  display: flex;
  flex-shrink: 0;
}
.loan-delete {
  color: var(--k-expense);
}
.loan-repayments {
  margin-top: 8px;
  padding-left: 32px;
}
.loan-repayments-title {
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.loan-repayment {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.loan-repayment-date {
  width: 6rem;
  flex-shrink: 0;
}
.loan-repayment-note {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.loan-repayment-amount {
  width: 7rem;
  flex-shrink: 0;
  text-align: right;
}
@media (max-width: 599px) {
  .loan-head {
    flex-wrap: wrap;
  }
  .loan-who {
    flex-basis: calc(100% - 40px);
  }
  .loan-figures {
    flex: 1;
    text-align: left;
    padding-left: 32px;
  }
  .loan-repayments {
    padding-left: 0;
  }
  .loan-repayment {
    flex-wrap: wrap;
  }
  .loan-repayment-note {
    flex: 1 1 10rem;
  }
}
</style>
