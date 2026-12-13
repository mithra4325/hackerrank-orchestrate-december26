# Tool-Calling Layer (`build_agent_tools`)

All 8 Gemini-callable tools share read-only SQLite connections, enforce `as_of` cutoffs, and are wrapped by `ToolBudgetState` (`max_tool_calls=16`) to track arguments, results, and remaining call budget:

1. `get_campaign_brief(campaign_id)` — Full campaign overview, qualifying outcome, budget, deadline.
2. `get_scope_performance(scope_id, as_of, ad_id=None)` — Cutoff-filtered deliveries, outcomes (distinguishing confirmed/pending/unavailable), and secondary rates.
3. `get_ad_limits(scope_id, ad_id, as_of)` — Latest limits satisfying both `effective_on <= as_of` and `reported_on <= as_of`.
4. `get_creative_details(ad_id)` — Ad copy, CTA, brand, `ad_source`, and media paths.
5. `inspect_creative(ad_id)` — Cached multimodal Gemini inspection of actual image/video bytes.
6. `get_ab_test_evidence(case_id, as_of)` — Comparison IDs, arms, varied/held-fixed elements, and pooled metrics.
7. `get_video_segment_evidence(scope_id, ad_id, as_of)` — Video segment start/end timestamps, playbacks, and CTA clicks.
8. `get_peer_benchmarks(case_id, as_of)` — Non-fundable competitor benchmarks only.
