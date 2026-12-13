# Context Strategy Comparison: Approach A (Full) vs. Approach B (Minimal)

- **Model:** `models/gemini-3.5-flash-lite`
- **Max tool calls:** `16`
- **Cases tested:** `case_01, case_02, case_03, case_12, case_32` (`10` total runs)

## Aggregate Summary

| Metric | Approach A (Full Context) | Approach B (Minimal Context) |
| --- | ---: | ---: |
| Runs | 5 | 5 |
| API / JSON parse errors | 0 | 1 |
| Passed all deterministic constraints | 3 / 5 | 3 / 5 |
| Budget reconciles (`alloc + unalloc == budget`) | 5 / 5 | 4 / 5 |
| All eligible ad/scope pairs considered | 4 / 5 | 2 / 5 |
| Runs using `inspect_creative` | 0 / 5 | 2 / 5 |
| Total tool calls (avg / case) | 0 (0.0) | 49 (9.8) |
| Total LLM turns | 5 | 56 |
| Combined input tokens | 59835 | 520353 |
| Combined output tokens | 14221 | 13528 |
| Combined total tokens (incl. multimodal) | 74056 | 533881 |
| Multimodal `inspect_creative` tokens | 0 | 5046 |

## Per-Case Breakdown

| Case | Strategy | Allocations | Unalloc | Tools (Count) | Inspect Creative | Tokens (In / Out / Total) | Eligible Considered | Violations |
| --- | :---: | --- | ---: | --- | :---: | ---: | :---: | --- |
| `case_01` | **A** | ad_13@scope_29=$110.0, ad_12@scope_110=$55.0 | $15.0 | 0 (none) | No | 8274 / 3468 / 11742 | 4/4 | None |
| `case_01` | **B** | ad_13@scope_29=$20.0 | $160.0 | 12 (get_scope_performance, get_scope_performance, get_ad_limits, get_ad_limits, get_ad_limits, get_ad_limits, get_creative_details, get_creative_details, get_ab_test_evidence, get_video_segment_evidence, get_video_segment_evidence, inspect_creative) | Yes | 93729 / 5315 / 99044 | 4/4 | None |
| `case_02` | **A** | ad_05@scope_54=$52.0, ad_04@scope_40=$75.0, ad_01@scope_40=$44.0 | $0.0 | 0 (none) | No | 14247 / 3411 / 17658 | 10/10 | exceeds_scope_cap:scope_40:119.0>77.0 |
| `case_02` | **B** | ad_01@scope_35=$171.0 | $0.0 | 0 (none) | No | 3871 / 885 / 4756 | 1/10 | ineligible_scope_funded:scope_35; exceeds_effective_cap:ad_01@scope_35:171.0>0.0; no_historical_delivery_in_scope:ad_01@scope_35 |
| `case_03` | **A** | ad_145@scope_76=$73.0 | $112.0 | 0 (none) | No | 14068 / 2440 / 16508 | 5/10 | no_historical_delivery_in_scope:ad_145@scope_76 |
| `case_03` | **B** | none | $None | 16 (get_scope_performance, get_scope_performance, get_scope_performance, get_scope_performance, get_ad_limits, get_creative_details, get_creative_details, get_creative_details, get_creative_details, get_creative_details, get_ad_limits, get_ad_limits, get_ad_limits, get_ad_limits, get_ab_test_evidence, get_peer_benchmarks) | No | 209932 / 615 / 210547 | 0/10 | invalid_or_missing_json |
| `case_12` | **A** | ad_53@scope_46=$73.0, ad_53@scope_101=$52.0 | $0.0 | 0 (none) | No | 16340 / 2921 / 19261 | 8/8 | None |
| `case_12` | **B** | ad_53@scope_101=$61.0, ad_53@scope_46=$64.0 | $0.0 | 12 (get_scope_performance, get_scope_performance, get_scope_performance, get_scope_performance, get_ad_limits, get_ad_limits, get_ad_limits, get_ad_limits, get_creative_details, get_creative_details, get_creative_details, get_creative_details) | No | 144907 / 2488 / 147395 | 4/8 | None |
| `case_32` | **A** | ad_102@scope_123=$40.0 | $0.0 | 0 (none) | No | 6906 / 1981 / 8887 | 2/2 | None |
| `case_32` | **B** | ad_102@scope_123=$40.0 | $0.0 | 9 (get_ab_test_evidence, get_creative_details, get_creative_details, get_scope_performance, get_scope_performance, get_ad_limits, get_ad_limits, inspect_creative, inspect_creative) | Yes | 67914 / 4225 / 72139 | 2/2 | None |

## Case-by-Case Diagnostic Notes (vs. `sample_output.csv`)

### `case_01` (`campaign_03`, `cost_per_outcome`, budget `$180.0`)
- **Worked sample reference:** ad_12@scope_110=$55, ad_13@scope_29=$110; unallocated `$15.0`
- **Approach A:** ad_13@scope_29=$110.0, ad_12@scope_110=$55.0; unallocated `$15.0`; missed eligible=[]; unfunded compliant scopes=[]; violations=[]
- **Approach B:** ad_13@scope_29=$20.0; unallocated `$160.0`; missed eligible=[]; unfunded compliant scopes=['scope_110']; violations=[]

### `case_02` (`campaign_01`, `cost_per_outcome`, budget `$171.0`)
- **Worked sample reference:** ad_05@scope_54=$77, ad_04@scope_40=$77; unallocated `$17.0`
- **Approach A:** ad_05@scope_54=$52.0, ad_04@scope_40=$75.0, ad_01@scope_40=$44.0; unallocated `$0.0`; missed eligible=[]; unfunded compliant scopes=[]; violations=['exceeds_scope_cap:scope_40:119.0>77.0']
- **Approach B:** ad_01@scope_35=$171.0; unallocated `$0.0`; missed eligible=['ad_01@scope_40', 'ad_01@scope_54', 'ad_02@scope_54', 'ad_03@scope_40', 'ad_03@scope_54', 'ad_04@scope_40', 'ad_04@scope_54', 'ad_05@scope_40', 'ad_05@scope_54']; unfunded compliant scopes=['scope_40', 'scope_54']; violations=['ineligible_scope_funded:scope_35', 'exceeds_effective_cap:ad_01@scope_35:171.0>0.0', 'no_historical_delivery_in_scope:ad_01@scope_35']

### `case_03` (`campaign_02`, `max_confirmed_outcomes`, budget `$185.0`)
- **Worked sample reference:** ad_06@scope_76=$73; unallocated `$112.0`
- **Approach A:** ad_145@scope_76=$73.0; unallocated `$112.0`; missed eligible=['ad_06@scope_115', 'ad_07@scope_115', 'ad_08@scope_115', 'ad_09@scope_115', 'ad_11@scope_115']; unfunded compliant scopes=[]; violations=['no_historical_delivery_in_scope:ad_145@scope_76']
- **Approach B:** none; unallocated `$None`; missed eligible=['ad_06@scope_115', 'ad_06@scope_76', 'ad_07@scope_115', 'ad_07@scope_76', 'ad_08@scope_115', 'ad_08@scope_76', 'ad_09@scope_115', 'ad_09@scope_76', 'ad_11@scope_115', 'ad_11@scope_76']; unfunded compliant scopes=['scope_76']; violations=['invalid_or_missing_json']

### `case_12` (`campaign_11`, `net_value`, budget `$125.0`)
- **Worked sample reference:** ad_53@scope_101=$75, ad_53@scope_46=$50; unallocated `$0.0`
- **Approach A:** ad_53@scope_46=$73.0, ad_53@scope_101=$52.0; unallocated `$0.0`; missed eligible=[]; unfunded compliant scopes=[]; violations=[]
- **Approach B:** ad_53@scope_101=$61.0, ad_53@scope_46=$64.0; unallocated `$0.0`; missed eligible=['ad_50@scope_101', 'ad_50@scope_46', 'ad_52@scope_101', 'ad_52@scope_46']; unfunded compliant scopes=[]; violations=[]

### `case_32` (`campaign_22`, `cost_per_outcome`, budget `$40.0`)
- **Worked sample reference:** ad_102@scope_123=$40; unallocated `$0.0`
- **Approach A:** ad_102@scope_123=$40.0; unallocated `$0.0`; missed eligible=[]; unfunded compliant scopes=[]; violations=[]
- **Approach B:** ad_102@scope_123=$40.0; unallocated `$0.0`; missed eligible=[]; unfunded compliant scopes=[]; violations=[]

