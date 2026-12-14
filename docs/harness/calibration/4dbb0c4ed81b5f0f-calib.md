# Critic calibration — calib split

Critic `4dbb0c4ed81b5f0f` · k=3 · 5/5 cases (incomplete) · cost 4.21 USD · 2026-12-14T12:17:29+00:00

Cross sample: unsloth/Qwen4-35B-A3B-GGUF · 115315 tokens in, 23623 out · 0.00 USD of the cost above

Calibrated (miss-rate upper bound ≤ 0.10): none.

> Clean cases are labelled by a heuristic: no fix commit touched the PR's Python sources within 30 days of the merge. Latent bugs slip past it, so false alarms on clean cases may be real findings. Mutant recall (miss rate on seeded violations) is the trustworthy number. Cases of one PR count once for every question its mutation does not touch.

Miss = a true violation with p under the `uncertain` threshold (it passes unseen). False alarm = a clean answer with p at or above `block`. Rates show the 95% Wilson interval and num/den.

| Question | n | miss rate | violations from | false alarms | accuracy | flip | Brier | ECE | invalid evidence |
|---|---|---|---|---|---|---|---|---|---|
| Q-NOTES-TRUTH | 2 | 0.00 [0.00, 0.79] (0/1) | 1 PRs | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.34, 1.00] (2/2) | 1.00 [0.21, 1.00] (1/1) | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-REGRESSION-TEST | 1 | - | 0 PRs | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.21, 1.00] (1/1) | - | 0.000 | 0.000 | 0.00 [0.00, 0.56] (0/3) |
| Q-SCOPE | 2 | 0.00 [0.00, 0.79] (0/1) | 1 PRs | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.34, 1.00] (2/2) | 1.00 [0.21, 1.00] (1/1) | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-SECRET-DATA | 1 | - | 0 PRs | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.21, 1.00] (1/1) | - | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-SERVICE-TEST | 2 | 0.00 [0.00, 0.66] (0/2) | 2 PRs | - | 1.00 [0.34, 1.00] (2/2) | - | 0.056 | 0.167 | 0.00 [0.00, 0.39] (0/6) |
| Q-TENANT-ISOLATION | 1 | - | 0 PRs | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.21, 1.00] (1/1) | - | 0.000 | 0.000 | 0.00 [0.00, 0.56] (0/3) |
| **all** | 9 | 0.00 [0.00, 0.49] (0/4) | 3 PRs | 0.00 [0.00, 0.43] (0/5) | 1.00 [0.70, 1.00] (9/9) | 1.00 [0.34, 1.00] (2/2) | 0.012 | 0.037 | 0.00 [0.00, 0.09] (0/39) |

## Reliability

| Question | p≈0.00 | p≈0.33 | p≈0.67 | p≈1.00 |
|---|---|---|---|---|
| Q-NOTES-TRUTH | 0.00 (n=1) | - | - | 1.00 (n=1) |
| Q-REGRESSION-TEST | 0.00 (n=1) | - | - | - |
| Q-SCOPE | 0.00 (n=1) | - | - | 1.00 (n=1) |
| Q-SECRET-DATA | 0.00 (n=1) | - | - | - |
| Q-SERVICE-TEST | - | - | 1.00 (n=1) | 1.00 (n=1) |
| Q-TENANT-ISOLATION | 0.00 (n=1) | - | - | - |
| **all** | 0.00 (n=5) | - | 1.00 (n=1) | 1.00 (n=3) |

## Reviewers

| Reviewer | agrees with gold | agrees with the other samples | invalid answers |
|---|---|---|---|
| claude | 1.00 [0.87, 1.00] (26/26) | 0.96 [0.87, 0.99] (50/52) | 0.00 [0.00, 0.13] (0/26) |
| local:unsloth/Qwen4-35B-A3B-GGUF | 0.92 [0.67, 0.99] (12/13) | 0.92 [0.76, 0.98] (24/26) | 0.00 [0.00, 0.23] (0/13) |
