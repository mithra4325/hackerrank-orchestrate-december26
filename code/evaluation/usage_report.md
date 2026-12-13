# Token Usage & Cost Report

- **Generated at:** `2026-12-13T17:36:35+05:30`
- **Provider:** Google Gemini Developer API (`google-genai` SDK, Free Tier)
- **Production 500-Case Run Status:** `52 / 500` completed (`52` persisted attempted runs)
- **Total Production Model Calls (Agent + Multimodal):** `212`
- **Total Production Input / Output / Total Tokens:** `1942262` / `181725` / `2123987`
- **Average Tokens per Executed Scored Request:** `40845.9` (`N/A` over 500 unexecuted requests until live API resumes)
- **Observed Actual Cost:** `$0.00` (Free Tier key; paid-tier cost rates not estimated without verified pricing table)

## Production Breakdown by Model

| Model | Cases | Agent Turns | Multimodal Calls | Input Tokens | Output Tokens | Total Tokens | Cost (Free Tier) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `models/gemini-3.1-flash-lite` | 3 | 56 | 8 | 604954 | 12454 | 617408 | `$0.00` |
| `models/gemini-3.5-flash-lite` | 49 | 139 | 9 | 1337308 | 169271 | 1506579 | `$0.00` |

## Recorded Non-Production Sample & Experiment Runs on Disk (Reference Only)

| Suite | Model | Runs | Agent Turns | Input Tokens | Output Tokens | Total Tokens | Multimodal Tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Context Strategy Exp — Approach A | `models/gemini-3.5-flash-lite` | 5 | 5 | 59835 | 14221 | 74056 | 0 |
| Context Strategy Exp — Approach B | `models/gemini-3.5-flash-lite` | 5 | 56 | 520353 | 13528 | 533881 | 5046 |
| Validation Sample Runs (Approach A) | `models/gemini-3.1-flash-lite` | 8 | 76 | 1349644 | 28087 | 1377731 | 16882 |
| Validation Sample Runs (Approach A) | `models/gemini-3.5-flash` | 2 | 0 | 0 | 0 | 0 | 0 |
| Validation Sample Runs (Approach A) | `models/gemini-3.5-flash-lite` | 6 | 14 | 244813 | 40917 | 285730 | 0 |
