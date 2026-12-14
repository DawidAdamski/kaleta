# Critic calibration — calib split

Critic `613e8b9ab733ffd9` · k=3 · 3/3 cases (incomplete) · cost 1.07 USD · 2026-11-16T01:48:29+00:00

Calibrated (miss-rate upper bound ≤ 0.10): none.

> Clean cases are labelled by a heuristic: no fix commit touched the PR's Python sources within 30 days of the merge. Latent bugs slip past it, so false alarms on clean cases may be real findings. Mutant recall (miss rate on seeded violations) is the trustworthy number.

Miss = a true violation with p under the `uncertain` threshold (it passes unseen). False alarm = a clean answer with p at or above `block`. Rates show the 95% Wilson interval and num/den.

| Question | n | miss rate | false alarms | accuracy | flip | Brier | ECE | invalid evidence |
|---|---|---|---|---|---|---|---|---|
| Q-NOTES-TRUTH | 3 | 0.00 [0.00, 0.79] (0/1) | 0.00 [0.00, 0.66] (0/2) | 1.00 [0.44, 1.00] (3/3) | 1.00 [0.21, 1.00] (1/1) | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-REGRESSION-TEST | 1 | - | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.21, 1.00] (1/1) | - | 0.000 | 0.000 | 0.00 [0.00, 0.56] (0/3) |
| Q-SCOPE | 3 | 0.00 [0.00, 0.79] (0/1) | 0.00 [0.00, 0.66] (0/2) | 1.00 [0.44, 1.00] (3/3) | 1.00 [0.21, 1.00] (1/1) | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-SECRET-DATA | 3 | - | 0.00 [0.00, 0.56] (0/3) | 1.00 [0.44, 1.00] (3/3) | - | 0.000 | 0.000 | 0.00 [0.00, 0.30] (0/9) |
| Q-TENANT-ISOLATION | 1 | - | 0.00 [0.00, 0.79] (0/1) | 1.00 [0.21, 1.00] (1/1) | - | 0.000 | 0.000 | 0.00 [0.00, 0.56] (0/3) |
| **all** | 11 | 0.00 [0.00, 0.66] (0/2) | 0.00 [0.00, 0.30] (0/9) | 1.00 [0.74, 1.00] (11/11) | 1.00 [0.34, 1.00] (2/2) | 0.000 | 0.000 | 0.00 [0.00, 0.10] (0/33) |

## Reliability

| Question | p≈0.00 | p≈0.33 | p≈0.67 | p≈1.00 |
|---|---|---|---|---|
| Q-NOTES-TRUTH | 0.00 (n=2) | - | - | 1.00 (n=1) |
| Q-REGRESSION-TEST | 0.00 (n=1) | - | - | - |
| Q-SCOPE | 0.00 (n=2) | - | - | 1.00 (n=1) |
| Q-SECRET-DATA | 0.00 (n=3) | - | - | - |
| Q-TENANT-ISOLATION | 0.00 (n=1) | - | - | - |
| **all** | 0.00 (n=9) | - | - | 1.00 (n=2) |
