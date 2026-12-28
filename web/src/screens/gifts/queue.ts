// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The writes of the gift grid, one after the other.
 *
 * Every write answers with the whole year's grid. Run at the same time, an older
 * answer could arrive last and put old totals back, or a newer one could miss a
 * write still under way. In a queue each answer holds every write before it, and
 * only the answer of the last write asked for is shown. When that one is refused,
 * the grid is read again, since what is shown may be behind.
 */
import type { components } from '../../generated/api';

type Grid = components['schemas']['GiftGrid'];

/** A write that answers with the grid, or `undefined` when it was refused. */
export type Write = () => Promise<Grid | undefined>;
export type Enqueue = (write: Write) => Promise<void>;

export function writeQueue(show: (grid: Grid) => void, reread: () => Promise<void>): Enqueue {
  let last: Promise<void> = Promise.resolve();
  let asked = 0;
  return (write) => {
    asked += 1;
    const mine = asked;
    last = last.then(async () => {
      const grid = await write();
      if (mine !== asked) return;
      if (grid === undefined) await reread();
      else show(grid);
    });
    return last;
  };
}
