// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * Moving the grid's widgets: by the pointer while Edit layout is on, by Alt+Arrow
 * at any time. No library: the grid needs moves within one list and nothing else.
 *
 * A drag reorders the grid as the pointer crosses the other widgets, as the old
 * page's SortableJS did, and saves once, when it is let go somewhere new.
 */
import { nextTick, ref, type Ref } from 'vue';
import { moveTo, type LayoutEntry } from './layoutMoves';

type Id = LayoutEntry['id'];

export interface GridEditing {
  readonly dragging: Ref<Id | null>;
  start(event: PointerEvent, id: Id): void;
  move(event: PointerEvent): void;
  end(): void;
  keydown(event: KeyboardEvent, id: Id): void;
}

const BACK = new Set(['ArrowUp', 'ArrowLeft']);
const ON = new Set(['ArrowDown', 'ArrowRight']);

interface Options {
  readonly layout: Ref<readonly LayoutEntry[]>;
  /** The cells on the page, by widget id. */
  readonly cell: (id: Id) => HTMLElement | null;
  readonly editing: Ref<boolean>;
  readonly save: () => void;
}

/** Alt+Arrow: one place back or on, saved, and the focus stays on the widget. */
function keyMove({ layout, cell, save }: Options, event: KeyboardEvent, id: Id): void {
  if (!event.altKey || event.ctrlKey || event.metaKey) return;
  const step = BACK.has(event.key) ? -1 : ON.has(event.key) ? 1 : 0;
  if (step === 0) return;
  event.preventDefault();
  const from = layout.value.findIndex((entry) => entry.id === id);
  const moved = moveTo(layout.value, from, from + step);
  if (moved === layout.value) return;
  layout.value = moved;
  save();
  // The cell is drawn anew in its place: the focus goes with it.
  void nextTick(() => cell(id)?.focus());
}

export function useGridEditing(options: Options): GridEditing {
  const { layout, cell, editing, save } = options;
  const dragging = ref<Id | null>(null);
  let before = '';

  function order(): string {
    return layout.value.map((entry) => entry.id).join(',');
  }

  function indexOf(id: Id): number {
    return layout.value.findIndex((entry) => entry.id === id);
  }

  function start(event: PointerEvent, id: Id): void {
    if (!editing.value || event.button !== 0) return;
    // The resize button is a button, not a handle.
    if ((event.target as Element | null)?.closest('button')) return;
    event.preventDefault();
    dragging.value = id;
    before = order();
    (event.currentTarget as Element | null)?.setPointerCapture?.(event.pointerId);
  }

  function move(event: PointerEvent): void {
    const id = dragging.value;
    if (id === null) return;
    const over = layout.value.findIndex((entry) => {
      if (entry.id === id) return false;
      const box = cell(entry.id)?.getBoundingClientRect();
      return (
        box !== undefined &&
        event.clientX >= box.left &&
        event.clientX <= box.right &&
        event.clientY >= box.top &&
        event.clientY <= box.bottom
      );
    });
    if (over >= 0) layout.value = moveTo(layout.value, indexOf(id), over);
  }

  function end(): void {
    if (dragging.value === null) return;
    dragging.value = null;
    if (order() !== before) save();
  }

  return { dragging, start, move, end, keydown: (event, id) => keyMove(options, event, id) };
}
