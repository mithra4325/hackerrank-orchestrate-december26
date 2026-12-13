# Dataset Directory (`dataset/`)

Contains the read-only kickoff inputs (~25 MB total, 131 files) for the 30 marketing campaigns.

- `marketing_requests.csv`: 500 scored marketing allocation requests (`case_36`–`case_643`).
- `sample_marketing_requests.csv` & `sample_output.csv`: 37 sample requests with worked reference plans.
- `output.csv`: Blank submission header template.
- `output_json.md`: Required JSON cell contract.
- `campaign_briefs/`: 30 Markdown campaign briefs (`campaign_01`–`campaign_30`).
- `media/`: Creative image/video assets referenced by `ads.sqlite`.
- Read-only SQLite databases:
  - `case_scopes.sqlite`, `ad_limits.sqlite`, `ads.sqlite`, `delivery_report.sqlite`, `outcome_reports.sqlite`, `secondary_reports.sqlite`, `ab_tests.sqlite`, `video_segment_metrics.sqlite`.
