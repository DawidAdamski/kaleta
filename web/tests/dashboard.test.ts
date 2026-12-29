// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';
import { ref } from 'vue';
import { useGridEditing } from '../src/screens/dashboard/gridEditing';
import { moveTo, nextSize, resized, type LayoutEntry } from '../src/screens/dashboard/layoutMoves';

const layout: readonly LayoutEntry[] = [
  { id: 'balance_card', cols: 2, rows: 2 },
  { id: 'month_card', cols: 2, rows: 2 },
  { id: 'cashflow_chart', cols: 4, rows: 2 },
];

test('a move takes a widget to its new place, and past either end goes nowhere', () => {
  expect(moveTo(layout, 0, 2).map((entry) => entry.id)).toEqual([
    'month_card',
    'cashflow_chart',
    'balance_card',
  ]);
  expect(moveTo(layout, 0, -1)).toBe(layout);
  expect(moveTo(layout, 2, 9)).toBe(layout);
});

test('the next size comes after the current one, and the first after the last', () => {
  const allowed = [
    { cols: 2, rows: 2 },
    { cols: 4, rows: 2 },
    { cols: 4, rows: 3 },
  ];
  expect(nextSize({ cols: 4, rows: 2 }, allowed)).toEqual({ cols: 4, rows: 3 });
  expect(nextSize({ cols: 4, rows: 3 }, allowed)).toEqual({ cols: 2, rows: 2 });
  expect(resized(layout, 'cashflow_chart', { cols: 2, rows: 2 })[2]).toEqual({
    id: 'cashflow_chart',
    cols: 2,
    rows: 2,
  });
});

test('Alt+Arrow moves the focused widget one place and saves; a plain arrow does nothing', () => {
  const grid = ref(layout);
  let saved = 0;
  const editing = useGridEditing({
    layout: grid,
    cell: () => null,
    editing: ref(false),
    save: () => (saved += 1),
  });

  editing.keydown(new KeyboardEvent('keydown', { key: 'ArrowDown' }), 'balance_card');
  expect(saved).toBe(0);
  editing.keydown(new KeyboardEvent('keydown', { key: 'ArrowDown', altKey: true }), 'balance_card');
  expect(grid.value.map((entry) => entry.id)).toEqual([
    'month_card',
    'balance_card',
    'cashflow_chart',
  ]);
  // At the top already: nothing moves, nothing is saved.
  editing.keydown(new KeyboardEvent('keydown', { key: 'ArrowUp', altKey: true }), 'month_card');
  expect(saved).toBe(1);
});

test('a drag starts only while Edit layout is on', () => {
  const grid = ref(layout);
  const editing = useGridEditing({
    layout: grid,
    cell: () => null,
    editing: ref(false),
    save: () => undefined,
  });
  editing.start(new PointerEvent('pointerdown', { button: 0 }), 'balance_card');
  expect(editing.dragging.value).toBeNull();
});
