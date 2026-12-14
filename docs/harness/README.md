# Harness: the owner's rules for goal mode

Everything in this folder is legislation in the sense of
[ADR-39](../adr/039-measurable-critic-deterministic-judge.md): the owner writes
it, the implementer agent cannot change it, and the gate and critic only read
it. See [goal-mode.md](../goal-mode.md) for how the loop uses it.

| Path | What it is |
|---|---|
| `protected-paths.txt` | paths the agent may not change (hook and gate) |
| `critic-questions.toml` | the narrow questions the critic answers, with evidence |
| `profile.toml` | the judge's law: vetoes, green-washing patterns, risk classes, thresholds, autonomy per class, calibration — signed by the owner |
| `calibration/` | the critic's exam: `case-set.toml` (what it is made of), the pinned test split, every case result with the raw replies, and the reports per critic hash |
| `runs/` | run logs, one hash-chained JSONL per plan, written by the gate and the critic |

## Which questions are calibrated

None yet, so every change stays capped at mode B. A question counts once a
complete test-split report for the current critic hash bounds its miss rate at
0.10 or less.

| Critic hash | Samples | Calibration |
|---|---|---|
| `36ef5368e55e44a3` | 3 × Claude | 17 calib cases (2026-11-16), incomplete: no question under the bar |
| `613e8b9ab733ffd9` | 2 × Claude + local Qwen3.8-27B | 3 calib cases (2026-11-16): the model is no longer in use |
| `4dbb0c4ed81b5f0f` | 2 × Claude + local Qwen4-35B-A3B | 5 of 204 calib cases (2026-12-14), a trial; this is what the gate uses now |

The reports in `calibration/` from 2026-11-16 were made before the labels were
corrected and stay as they were.

Changes here need maintainer mode (`KALETA_HARNESS_MAINTAINER=1 claude`).
The gate reads `profile.toml` and `protected-paths.txt` as they are on the
merge-base, so a diff cannot change the law it is judged by. Bump
`[meta] version` and `signed` when you change the profile.
