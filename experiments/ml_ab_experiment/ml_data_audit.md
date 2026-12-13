# ML Dataset & Split Integrity Audit (`v2.0.0-zero-leakage`)

> **Preserved Historical Audit:** The earlier temporal/grouped-CV dataset audit from Phase 1 is preserved untouched at [ml_data_audit_v1_temporal.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_data_audit_v1_temporal.md).

---

## 1. Source Relational Structure & Target Construction

Historical delivery examples are extracted in read-only mode across the SQLite sources in `dataset/` (`code/ml/data_builder.py`):
- `delivery_report.sqlite` (`deliveries`): Base observational unit (`delivery_id`, `ad_id`, `scope_id`, `delivery_date`, `spend_usd`, `impressions`, `clicks`, `interactions`, `video_starts`, `reported_on`).
- `outcome_reports.sqlite` (`outcome_reports`): Joined on `(delivery_id, stage='outcome')`, keeping only the latest `reported_on` snapshot with `settlement_status == 'settled'` and non-NULL `confirmed_outcomes`.
- `secondary_reports.sqlite` (`secondary_reports`): Joined on `delivery_id` (taking latest `reported_on` snapshot with numeric/settled `rate` where available).
- `ads.sqlite` (`ads`) + `case_scopes.sqlite` (`case_scopes`): Joined on `ad_id` and `scope_id` for creative metadata (`ad_copy`, `cta`, `media_path`, `brand`, `ad_source`, `campaign_id`) and static target scope dimensions (`case_id`, `country`, `platform`, `channel`, `device`, `os`, `language`, `age_band`, `eligible`, `max_spend_usd`).
- `ad_limits.sqlite` (`ad_limits`) & `video_segment_metrics.sqlite` (`video_segments`): Audited prior to modeling; `ad_limits` has 100% missingness at historical delivery timestamps and is excluded from features, while `video_segments` is a post-delivery metric and excluded from pre-delivery prediction features.

**Two independent targets evaluated:**
1. **`confirmed_outcomes`**: Settled integer/float outcome count per delivery.
2. **`outcomes_per_usd`**: Defined cleanly as `confirmed_outcomes / spend_usd` (`spend_usd > 0` for all `1,998` usable deliveries, avoiding division-by-zero on the `20` zero-outcome rows where raw cost-per-outcome is mathematically undefined).

---

## 2. Dataset Filtering Funnel & Exclusions

Every record in `delivery_report.sqlite` (`2,155` rows, spanning `2025-02-18` to `2026-12-09`) is explicitly accounted for:

| Filter Step | Rows Excluded | Rows Remaining | Reason |
| :--- | ---: | ---: | :--- |
| Raw rows in `delivery_report.sqlite` | — | **2,155** | Full historical delivery archive |
| Exclude `ad_source == 'peer'` (`ads.sqlite`) | -45 | 2,110 | Peer benchmarks cannot receive client budget |
| Exclude `outcome_stage` missing (`stage='outcome'`) | -42 | 2,068 | No target observation in `outcome_reports.sqlite` |
| Exclude `pending` / `unsettled` latest outcome snapshots | 0 | 2,068 | All 2,068 latest outcome snapshots are `settled` |
| Deduplicate exact 6-tuple delivery clones | -70 | **1,998** | Identical `(ad_id, delivery_date, impressions, clicks, spend_usd, confirmed_outcomes)` clones |

**Usable Dataset Coverage (`n = 1,998`):**
- Distinct campaigns: **`30`**
- Distinct client ads: **`207`**
- Distinct request `case_id`s: **`525`**
- Scope eligibility distribution: **`1,320` eligible (`eligible=1`)**, **`678` ineligible (`eligible=0`)**
- Zero-outcome deliveries: **`20`** (`1.00%`)
- Delivery date range: **`2025-02-18` to `2026-12-09`** (`660` days span)

---

## 3. Near-Duplicate Connected-Component Grouping & 70/15/15 Random Split

Before splitting, `assign_near_duplicate_groups()` in `code/ml/data_builder.py` groups remaining non-clone near-duplicates via Union-Find across three similarity keys:
1. Same `(ad_id, delivery_date, impressions, clicks, spend_usd)` (captures `delivery_1061` / `delivery_923` with outcomes `27` vs `13`).
2. Same `(ad_id, impressions, clicks, spend_usd)` across different delivery dates (`18` pairs).
3. Same `(campaign_id, impressions, clicks, spend_usd, confirmed_outcomes)` across repeated deliveries.

- **Total Split Groups:** `1,979` (`19` multi-record groups covering `38` records; max group size `2`).
- **Random Seed:** **`42`** (`grouped_random_train_val_test_split`, `group_key="split_group_id"`).

| Split | Records | Share | Purpose in Protocol |
| :--- | ---: | ---: | :--- |
| **Train** | **1,399** | 70.02% | Fit preprocessors (`SimpleImputer`, `StandardScaler`, `OneHotEncoder`), `prior_*` history pool, `date_period` bins, and model weights |
| **Validation** | **300** | 15.02% | Select best hyperparameter config per model family and best model family per target/experiment |
| **Final Test** | **299** | 14.96% | Evaluated **once** after all modeling choices and leakage checks were finalized |
| **Total** | **1,998** | **100.00%** | Exact union, 0 pairwise overlap, 0 split-group crossings |

*(Exact reproducible `train_delivery_ids`, `val_delivery_ids`, and `test_delivery_ids` are recorded inside `code/evaluation/ml_experiment_results.json` under `split_metadata`.)*

---

## 4. Target Distributions & Missingness (`n = 1,998`)

### Target & Key Quantitative Distributions

| Field | Count | Min | P25 | Median | P75 | P95 | Max | Mean |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `confirmed_outcomes` | 1,998 | 0.0 | 23.0 | 77.0 | 147.0 | 266.0 | 480.0 | 95.9645 |
| `outcomes_per_usd` | 1,998 | 0.0000 | 0.1414 | 0.2063 | 0.2805 | 0.4242 | 0.6364 | 0.2210 |
| `click_to_outcome_rate` | 1,998 | 0.0000 | 0.0539 | 0.0851 | 0.1309 | 0.2164 | 0.3966 | 0.0981 |
| `spend_usd` | 1,998 | 36.00 | 79.45 | 446.95 | 751.77 | 1368.15 | 4187.54 | 517.1428 |

### Missing-Value Percentages (Raw Fields Prior to Split-Safe Imputation)

| Raw Field | Missing % | Handling |
| :--- | ---: | :--- |
| `spend_usd`, `impressions`, `clicks`, `interactions`, `region`, `funnel_count` | 0.00% | Same-delivery `impressions`/`clicks`/`interactions`/`funnel_count` excluded from features (post-outcome) |
| `language` | 0.20% | Categorical constant imputation (`"__missing__"`) fit on train only |
| `secondary_rate` | 0.30% | Only used from `train_idx` prior deliveries before `delivery_date` |
| `scope_max_spend_usd` | 40.24% | Median imputation + missingness indicator (`has_scope_cap`) fit on train only |
| `video_starts` | 57.01% | Excluded from features (post-delivery / non-video missingness) |
| `prior_ad_limit_max_spend` | 100.00% | Excluded (no historical limit records precede historical deliveries) |

---

## 5. Controlled Experiment A vs. Experiment B Feature Specification

- **Strictly Excluded Features:** All target values, post-delivery counts/rates (`impressions`, `clicks`, `ctr`, `cpc`, `secondary_rate`, `video_starts`, `video_segments`), record identifiers (`delivery_id`, `ad_id`, `scope_id`, `campaign_id`, `case_id`), raw dates, and `days_since_last_ad_delivery`.
- **`prior_*` History Isolation:** All 24 historical prior features (`prior_ad_*`, `prior_ad_region_*`, `prior_camp_*`, `prior_channel_*`, and `expected_outcomes_from_*`) are computed strictly from `train_idx` deliveries with `delivery_date < target.delivery_date`.

### Feature Counts
- **Experiment A (`A_no_date`, 42 features):** `33` numeric features + `9` categorical features (`creative_format`, `platform`, `channel`, `device`, `os`, `age_band`, `country`, `cta_label`, `language`). Zero date features.
- **Experiment B (`B_with_date_period`, 43 features):** Identical `42` features + `1` categorical feature (`date_period`), keeping model families, hyperparameter grids, preprocessors, and split indices completely identical.

### Train-Only Equal-Width Date-Period Boundaries (`n_periods = 8`, Span = `660` Days)

Fitted solely on `train_idx` `delivery_date` range (`2025-02-18` to `2026-12-09`) by `compute_date_period_bins()`:

| Category | Start Date | End Date (Inclusive) |
| :--- | :---: | :---: |
| `period_00` | `2025-02-18` | `2025-05-10` |
| `period_01` | `2025-05-11` | `2025-08-01` |
| `period_02` | `2025-08-02` | `2025-10-22` |
| `period_03` | `2025-10-23` | `2026-01-13` |
| `period_04` | `2026-01-14` | `2026-04-05` |
| `period_05` | `2026-04-06` | `2026-06-27` |
| `period_06` | `2026-06-28` | `2026-09-17` |
| `period_07` | `2026-09-18` | `2026-12-09` |

Unseen dates outside `[2025-02-18, 2026-12-09]` map safely to `"before_train_range"` / `"after_train_range"` (`OneHotEncoder(handle_unknown="ignore")`).
