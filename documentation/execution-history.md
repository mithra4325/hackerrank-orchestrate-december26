# Execution History Summary

- **Production Checkpoint (`logs/production-runs/`):** **`52 / 500`** scored cases (`case_36` through `case_103`) completed and passed all independent evaluator checks (`52 / 52` PASS; `0` failed; `448` pending `case_106`–`case_643`).
- **Run Breakdown:**
  - Run 1 (`15:50`–`15:59 +05:30`): `21` completed (`case_36`–`case_63`), halted cleanly on Free-Tier `PerDay` exhaustion at `case_64`.
  - Run 2 (`16:08`–`16:22 +05:30`, new key): Recovered `case_64` and completed through `case_80` (`34` total; stopped on user command during `case_81`).
  - Run 3 (`16:30`–`16:35 +05:30`, new key, bounded `<= case_100`): Recovered `case_75` and completed all `15 / 15` remaining cases through `case_100` (`49` total).
  - Run 4 (`17:01`–`17:02 +05:30`, `models/gemini-3.5-flash-lite` fixed): Completed `+3` cases (`case_101`, `case_102`, `case_103`; `52` total; `2,123,987` total tokens, `$0.00` Free Tier).
- **Offline Regression & Tests:** `37 / 37` worked sample regression PASS (`L1 = $0.0`); `23 / 23` unit/integration/storage tests PASS.
