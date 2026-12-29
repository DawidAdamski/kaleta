// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The remaining balance month by month, as `views/credit_calculator.py` drew it: the
 * loan as a solid line, and with the overpayment as a dashed one that stays at 0 once
 * the loan is paid. Balances are only turned into heights here.
 */
import type { ChartColours, ChartOption, LineSeriesOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { plotted, themed, TOOLTIP, VALUE_LABEL } from '../reports/reportChart';
import { monthText } from './calculatorText';

type Simulation = components['schemas']['LoanSimulation'];

/** About ten month names under the axis, however long the loan. */
const LABELS = 10;

export function balanceChart(loan: Simulation, colours: ChartColours): ChartOption {
  const months = loan.schedule.map((row) => monthText(row.date));
  const series: LineSeriesOption[] = [
    {
      name: t('credit_calculator.standard'),
      type: 'line',
      data: loan.schedule.map((row) => plotted(row.balance)),
      smooth: true,
      showSymbol: false,
      lineStyle: { color: colours.ink, width: 2 },
      itemStyle: { color: colours.ink },
      areaStyle: { color: colours.ink, opacity: 0.08 },
    },
  ];
  const overpaid = loan.overpayment?.schedule;
  if (overpaid !== undefined) {
    series.push({
      name: t('credit_calculator.with_overpayment'),
      type: 'line',
      // Paid off: nothing is left in the months the loan would still have run.
      data: loan.schedule.map((_, index) => plotted(overpaid[index]?.balance ?? '0')),
      smooth: true,
      showSymbol: false,
      lineStyle: { color: colours.income, width: 2, type: 'dashed' },
      itemStyle: { color: colours.income },
      areaStyle: { color: colours.income, opacity: 0.06 },
    });
  }
  return themed(
    {
      animation: false,
      tooltip: { trigger: 'axis', ...TOOLTIP },
      legend: { data: series.map((line) => String(line.name)), top: 0 },
      grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: {
        type: 'category',
        data: months,
        axisLabel: {
          rotate: 45,
          interval: Math.max(Math.floor(months.length / LABELS), 1) - 1,
        },
      },
      yAxis: { type: 'value', axisLabel: VALUE_LABEL },
      series,
    },
    colours,
  );
}
