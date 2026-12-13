# ML Phase 1–3 Data Audit & Feature Engineering Specification

## 1. Schema & Relationship Audit Across the 8 SQLite Databases

All inspection and feature extraction reads strictly from the 8 SQLite databases in `dataset/` (`mode=ro`). Request/evaluation CSVs (`marketing_requests.csv`, `sample_marketing_requests.csv`, `sample_output.csv`, `output.csv`) are **never** used as training labels.

- `delivery_report.sqlite` (`2,155` rows, `2025-02-18` to `2026-12-09`): Core observational grain (`delivery_id`), joined to `ads.sqlite` (`ad_id`) and `case_scopes.sqlite` (`scope_id`).
- `ads.sqlite` (`221` rows across `30` campaigns): `207` `campaign` ads (`2,110` deliveries) and `14` `peer` ads (`45` deliveries).
- `case_scopes.sqlite` (`1,239` rows): `1,194` client scopes (`case_id IS NOT NULL`, `eligible` in `{0, 1}`) and `45` peer scopes (`case_id IS NULL`).
- `outcome_reports.sqlite` (`4,571` rows): `2,289` `stage='funnel'` rows and `2,282` `stage='outcome'` rows (`167` multi-snapshot `(delivery_id, event, stage)` groups). Funnel snapshots arrive `1–25` days after `delivery_date` (median `2` days); outcome snapshots arrive `2–243` days after `delivery_date` (median `4` days). Across all `2,068` settled campaign deliveries with both stages, `confirmed_outcomes <= funnel_count <= clicks` holds with `0` violations.
- `secondary_reports.sqlite` (`2,193` rows): `2,116` unique `(delivery_id, metric)` pairs (`76` multi-snapshot pairs).
- `ad_limits.sqlite` (`792` rows): Ad/scope caps with both `effective_on` and `reported_on`. None (`100.0%` missing) are reported and effective strictly before `delivery_date`, so ad-limit values are excluded from pre-delivery ML features and handled strictly by the deterministic layer.
- `ab_tests.sqlite` (`210` rows across `98` comparisons) & `video_segment_metrics.sqlite` (`594` rows across `270` deliveries): Auxiliary comparison and video-retention tables not required as mandatory features for tabular delivery forecasting.

## 2. Usable Training Examples & Deduplication

| Filter Step | Count | Notes |
| --- | ---: | --- |
| Total `delivery_report` rows | `2,155` | `2025-02-18` to `2026-12-09` |
| Excluded: `ad_source == 'peer'` | `-45` | Non-fundable competitor benchmarks |
| Excluded: missing `stage == 'outcome'` | `-42` | Funnel-only deliveries (`outbound_click` / `landing_page_session`) |
| Excluded: pending/unsettled latest snapshot | `-0` | All `2,068` campaign outcome deliveries eventually settle in the archive (note: `32` are still pending at their specific `case_id` `as_of` date) |
| Excluded: exact signature clones | `-70` | Identical `(ad_id, delivery_date, impressions, clicks, spend_usd, confirmed_outcomes)` cloned across `case_id` pairs |
| **Usable unique training examples** | **`1,998`** | `30` campaigns, `207` client ads, `525` cases (`1,320` with `eligible=1`, `678` with `eligible=0`) |

## 3. Candidate Prediction Targets & Missingness

### Targets Evaluated
1. **Task A — `confirmed_outcomes`** (primary regression target, count per delivery): Defined for all `1,998` records (`20` zeros, `0` undefined). Enables safe derivation of `expected_cost_per_outcome_usd = spend_usd / pred_outcomes` when `pred_outcomes > 0.5`.
2. **Task B — `outcomes_per_usd`** (`confirmed_outcomes / spend_usd`): Defined for all `1,998` records (`spend_usd > 0` on 100% of rows). Measures spend efficiency directly across wide spend scales (`$36–$4,187`).
3. **Why raw `cost_per_outcome` is not modeled directly:** Undefined (division by zero) on the `20` zero-outcome deliveries and heavily skewed by small-count denominators.
4. **Why `net_value` is not modeled directly:** `outcome_value_usd` and `incentive_cost_usd` are request-level commercial terms (present on only `36/500` and `10/500` scored rows in `marketing_requests.csv`, or embedded per-ad in natural-language questions), not in SQLite outcome labels. `net_value` must be computed deterministically from predicted/confirmed outcomes and request terms.

### Distribution of Targets & Key Columns (`n = 1,998`)

| Field | Min | P25 | Median | P75 | P95 | Max | Mean | Missing % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `confirmed_outcomes` | `0` | `23` | `77` | `147` | `266` | `480` | `95.96` | `0.00%` |
| `outcomes_per_usd` | `0.000` | `0.1414` | `0.2063` | `0.2805` | `0.4242` | `0.6364` | `0.2210` | `0.00%` |
| `click_to_outcome_rate` | `0.000` | `0.0539` | `0.0851` | `0.1309` | `0.2164` | `0.3966` | `0.0981` | `0.00%` |
| `spend_usd` | `36.00` | `79.45` | `446.95` | `751.77` | `1368.15` | `4187.54` | `517.14` | `0.00%` |
| `video_starts` | — | — | — | — | — | — | — | `57.01%` |
| `scope_max_spend_usd` | — | — | — | — | — | — | — | `40.24%` |
| `secondary_rate` | — | — | — | — | — | — | — | `0.30%` |
| `language` | — | — | — | — | — | — | — | `0.20%` |

## 4. Leak-Free Temporal Feature Construction (`code/ml/features.py`)

Because the agent estimates future performance **before** funding a delivery (when future `impressions`, `clicks`, `interactions`, `video_starts`, and `funnel_count` of the target delivery do not yet exist), **none** of the target delivery's post-booking metrics are used as features.

For every target observation at cutoff `t_cut = delivery_date` (training uses `< t_cut`; prospective inference at `as_of` uses `<= as_of`):
- **Booking & Metadata Features:** `spend_usd`, `log_spend_usd`, `eligible`, `has_scope_cap`, `scope_max_spend_usd`, `ad_copy_len`, `has_ad_copy`, `has_cta`, `media_count`, and categorical scope/creative attributes (`creative_format`, `platform`, `channel`, `device`, `os`, `age_band`, `country`, `cta_label`, `language`). `campaign_id` and `ad_id` are excluded as one-hot IDs so models cannot memorize campaign intercepts across splits.
- **Strictly Prior Historical Aggregations (`h.delivery_date < t_cut` AND `h.outcome_reported_on < t_cut`):**
  - Same `ad_id`: `prior_ad_deliveries`, `prior_ad_spend_sum`, `prior_ad_outcomes_sum`, `prior_ad_outcomes_per_usd` (missing `22.07%`), `prior_ad_last_outcomes_per_usd`, `prior_ad_ctr`, `prior_ad_cvr`, `prior_ad_cpc`, `prior_ad_avg_spend`, `prior_ad_secondary_rate` (missing `22.62%`, using `secondary_reported_on < t_cut`), `days_since_last_ad_delivery`.
  - Same `(ad_id, region)`: `prior_ad_region_deliveries`, `prior_ad_region_outcomes_per_usd` (missing `37.99%`), `prior_ad_region_cvr`.
  - Same `campaign_id`: `prior_camp_deliveries`, `prior_camp_spend_sum`, `prior_camp_outcomes_sum`, `prior_camp_outcomes_per_usd` (missing `4.90%`), `prior_camp_ctr`, `prior_camp_cvr`, `prior_camp_secondary_rate`.
  - Same `channel` (cross-campaign): `prior_channel_deliveries`, `prior_channel_outcomes_per_usd`.
  - Domain expectation interactions: `expected_outcomes_from_ad_prior = spend_usd * prior_ad_outcomes_per_usd` and `expected_outcomes_from_camp_prior = spend_usd * prior_camp_outcomes_per_usd`.

## 5. Dataset Limitations

1. **Wide Spend Regime (`$36–$4,187`):** `1,334` historical archive deliveries exceed `$150` (`mean=$517`), whereas scored requests typically allocate `$40–$200` per booking.
2. **Staggered Campaign Timelines:** Several campaigns (`campaign_02`, `campaign_04`, `campaign_11`, `campaign_15`) run exclusively after `2026-11-01`, so a single global chronological split mixes temporal forecasting with cold-start unseen campaigns—necessitating both **within-campaign temporal splits** and **campaign-grouped CV**.
3. **Cold-Start Ads & Sparsity:** `22.07%` of deliveries lack prior settled history for the exact `ad_id`, and `37.99%` lack prior history for `(ad_id, region)`.
4. **No Secondary-Metric Target Coverage for All Limits:** Secondary metric definitions vary across `33+` campaign-specific failure/return rates, so ML does not replace deterministic secondary compliance checks.
