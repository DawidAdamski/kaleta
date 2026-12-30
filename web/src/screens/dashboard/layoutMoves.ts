// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * What a drag, a resize or Alt+Arrow does to a layout: a new list, nothing saved.
 * The sizes a widget may take come from the API's catalogue.
 */
import type { components } from '../../generated/api';

export type LayoutEntry = components['schemas']['DashboardLayoutEntry'];
export type WidgetSize = components['schemas']['WidgetSizeResponse'];

/** The layout with the widget at `from` moved to `to`; the same list when nothing moves. */
export function moveTo(
  layout: readonly LayoutEntry[],
  from: number,
  to: number,
): readonly LayoutEntry[] {
  const target = Math.max(0, Math.min(layout.length - 1, to));
  if (from < 0 || from >= layout.length || from === target) return layout;
  const moved = [...layout];
  const [entry] = moved.splice(from, 1);
  if (entry === undefined) return layout;
  moved.splice(target, 0, entry);
  return moved;
}

/** The size after `current` in `allowed`, from the start again after the last. */
export function nextSize(current: WidgetSize, allowed: readonly WidgetSize[]): WidgetSize {
  const at = allowed.findIndex((size) => size.cols === current.cols && size.rows === current.rows);
  return allowed[(at + 1) % allowed.length] ?? current;
}

/** The layout with one widget at another size. */
export function resized(
  layout: readonly LayoutEntry[],
  id: LayoutEntry['id'],
  size: WidgetSize,
): readonly LayoutEntry[] {
  return layout.map((entry) => (entry.id === id ? { ...entry, ...size } : entry));
}
