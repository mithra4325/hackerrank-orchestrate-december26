# Official Campaign Allocation Evaluator Report

- **Generated at:** `2026-12-13T17:36:35+05:30`
- **Scored dataset cases:** `500` (`dataset/marketing_requests.csv`)
- **Root `output.csv` status:** present=`True`, rows=`52`, complete_500=`False`
- **Production checkpoint state (`C:\Users\mithr\Downloads\hackerrank-orchestrate-december26\logs\production-runs`):** completed=`52`, failed=`0`, pending=`448`
- **Latest live API probe:** `{"available": true, "checked_at": "2026-12-13T16:30:43+05:30", "model": "models/gemini-3.5-flash-lite", "error_category": null, "error": null, "usage": {"input_tokens": 11, "output_tokens": 5, "total_tokens": 16}}`
- **Scored overall pass rate:** `52 / 500` (cannot claim full scored completion while `448` cases remain pending)

## Sample Baseline & Evaluator Regression (`37 / 37` Sample Requests vs. `sample_output.csv`)

| Dimension | Passed / Total | Notes |
| --- | ---: | --- |
| CSV Structural Validity | `True` | `dataset/sample_output.csv` |
| JSON / Schema Valid | `37 / 37` | Independent structural check |
| Hard Constraints Valid (Budget, Eligibility, Caps, Secondary) | `37 / 37` | `$1e-6` tolerance & DB allowlists |
| Evidence & Temporal Cutoff Valid (`<= as_of`) | `37 / 37` | Source IDs, client/peer, numbers, NULL/pending |
| Primary Objective Consistency Valid | `37 / 37` | `cost_per_outcome`, `net_value`, `max_confirmed_outcomes` |
| Overall Evaluator Pass (`37`-sample reference) | `37 / 37` | Combines schema + constraints + evidence + objective |
| Exact Ground-Truth Match (post-hoc sanity vs self) | `37 / 37` | L1 error `0.0` |

## Scored Case Verdicts (`500` Requests in `dataset/marketing_requests.csv`)

| `case_id` | `campaign_id` | `objective` | Execution Status | Evaluator Verdict | Details |
| --- | --- | --- | --- | --- | --- |
| `case_36` | `campaign_02` | `net_value` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_37` | `campaign_21` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_38` | `campaign_15` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_41` | `campaign_04` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_43` | `campaign_09` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_44` | `campaign_11` | `net_value` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_46` | `campaign_13` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_47` | `campaign_13` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_48` | `campaign_12` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_49` | `campaign_16` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_50` | `campaign_01` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_52` | `campaign_16` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_54` | `campaign_09` | `max_confirmed_outcomes` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_55` | `campaign_10` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_57` | `campaign_06` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_58` | `campaign_28` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_59` | `campaign_22` | `net_value` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_60` | `campaign_16` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_61` | `campaign_14` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_62` | `campaign_29` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_63` | `campaign_06` | `max_confirmed_outcomes` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_64` | `campaign_28` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_65` | `campaign_13` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_67` | `campaign_26` | `net_value` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_68` | `campaign_20` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_70` | `campaign_20` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_71` | `campaign_25` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_72` | `campaign_19` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_73` | `campaign_29` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_74` | `campaign_27` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_75` | `campaign_12` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_76` | `campaign_04` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_77` | `campaign_10` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_78` | `campaign_20` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_80` | `campaign_23` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_81` | `campaign_26` | `net_value` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_82` | `campaign_29` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_83` | `campaign_17` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_85` | `campaign_21` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_86` | `campaign_27` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_87` | `campaign_03` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_88` | `campaign_01` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_89` | `campaign_07` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_90` | `campaign_02` | `max_confirmed_outcomes` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_91` | `campaign_13` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_93` | `campaign_08` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_94` | `campaign_16` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_99` | `campaign_15` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_100` | `campaign_27` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_101` | `campaign_22` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_102` | `campaign_03` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_103` | `campaign_12` | `cost_per_outcome` | `completed` | `PASS` | schema=True, constraints=True, evidence=True, objective=True |
| `case_106` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_107` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_109` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_111` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_112` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_113` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_114` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_115` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_116` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_117` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_118` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_119` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_121` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_122` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_123` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_124` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_126` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_127` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_128` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_129` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_131` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_132` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_133` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_134` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_135` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_138` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_139` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_140` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_141` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_142` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_143` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_145` | `campaign_20` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_147` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_148` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_149` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_150` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_151` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_152` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_153` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_155` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_156` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_157` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_158` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_160` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_161` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_162` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_164` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_165` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_166` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_168` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_169` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_170` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_171` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_172` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_173` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_175` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_176` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_177` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_178` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_179` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_180` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_182` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_183` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_184` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_188` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_189` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_190` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_191` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_192` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_193` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_195` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_196` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_197` | `campaign_17` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_198` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_199` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_200` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_201` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_202` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_205` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_207` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_208` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_209` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_210` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_211` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_212` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_213` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_214` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_215` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_216` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_217` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_218` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_219` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_221` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_222` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_224` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_225` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_226` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_227` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_228` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_229` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_231` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_232` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_233` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_234` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_235` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_236` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_237` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_238` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_240` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_241` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_242` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_243` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_244` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_245` | `campaign_07` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_246` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_247` | `campaign_28` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_249` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_250` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_251` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_253` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_254` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_255` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_256` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_257` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_258` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_260` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_261` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_263` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_264` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_265` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_266` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_267` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_268` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_270` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_272` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_273` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_274` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_275` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_276` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_277` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_281` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_282` | `campaign_07` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_283` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_285` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_287` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_288` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_289` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_290` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_291` | `campaign_27` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_293` | `campaign_03` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_294` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_295` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_296` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_297` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_298` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_299` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_300` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_302` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_303` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_304` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_305` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_306` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_307` | `campaign_09` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_308` | `campaign_28` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_309` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_311` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_312` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_313` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_314` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_315` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_316` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_317` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_318` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_319` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_320` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_322` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_323` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_325` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_326` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_327` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_328` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_329` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_330` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_331` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_332` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_333` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_334` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_335` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_336` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_337` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_339` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_340` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_342` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_343` | `campaign_18` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_346` | `campaign_20` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_347` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_348` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_349` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_350` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_351` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_352` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_353` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_354` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_355` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_358` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_359` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_360` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_361` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_362` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_364` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_365` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_366` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_367` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_370` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_371` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_372` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_374` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_375` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_376` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_377` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_378` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_379` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_380` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_382` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_383` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_384` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_385` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_386` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_387` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_388` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_389` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_390` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_391` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_392` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_393` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_394` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_395` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_396` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_397` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_398` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_399` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_400` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_401` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_402` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_404` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_406` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_407` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_408` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_409` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_411` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_412` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_413` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_414` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_415` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_416` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_417` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_418` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_419` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_421` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_422` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_423` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_424` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_425` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_426` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_427` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_429` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_430` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_431` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_432` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_433` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_434` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_435` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_436` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_437` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_438` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_440` | `campaign_06` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_441` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_442` | `campaign_03` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_443` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_444` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_446` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_447` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_448` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_449` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_450` | `campaign_27` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_451` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_452` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_453` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_454` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_455` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_456` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_457` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_458` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_459` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_460` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_461` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_462` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_463` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_464` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_465` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_466` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_467` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_468` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_469` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_470` | `campaign_22` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_471` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_472` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_473` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_474` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_477` | `campaign_03` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_479` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_480` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_481` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_482` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_483` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_484` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_485` | `campaign_10` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_486` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_487` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_488` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_490` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_491` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_492` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_494` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_495` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_497` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_498` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_499` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_500` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_501` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_502` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_503` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_505` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_507` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_510` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_512` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_513` | `campaign_22` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_514` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_515` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_516` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_517` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_518` | `campaign_27` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_519` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_520` | `campaign_03` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_521` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_522` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_523` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_525` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_526` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_528` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_529` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_531` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_532` | `campaign_02` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_533` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_534` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_535` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_536` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_537` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_538` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_539` | `campaign_01` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_541` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_542` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_543` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_544` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_545` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_546` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_547` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_548` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_550` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_551` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_552` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_553` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_554` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_555` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_556` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_557` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_559` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_561` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_562` | `campaign_12` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_565` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_567` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_568` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_569` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_570` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_571` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_572` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_573` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_574` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_575` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_576` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_577` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_578` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_579` | `campaign_05` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_580` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_581` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_582` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_584` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_585` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_586` | `campaign_17` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_587` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_588` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_589` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_590` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_591` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_592` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_593` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_595` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_596` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_597` | `campaign_02` | `max_confirmed_outcomes` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_598` | `campaign_07` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_599` | `campaign_13` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_600` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_601` | `campaign_03` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_602` | `campaign_28` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_603` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_604` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_605` | `campaign_15` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_606` | `campaign_11` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_607` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_608` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_609` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_610` | `campaign_26` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_611` | `campaign_29` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_612` | `campaign_06` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_613` | `campaign_24` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_614` | `campaign_04` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_617` | `campaign_20` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_618` | `campaign_09` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_619` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_620` | `campaign_14` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_621` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_622` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_624` | `campaign_25` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_625` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_626` | `campaign_18` | `net_value` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_627` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_628` | `campaign_18` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_629` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_631` | `campaign_21` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_632` | `campaign_17` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_634` | `campaign_08` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_635` | `campaign_30` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_638` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_639` | `campaign_16` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_640` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_641` | `campaign_19` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_642` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
| `case_643` | `campaign_23` | `cost_per_outcome` | `pending` | `PENDING_NOT_EXECUTED` | Not executed (awaiting live Gemini API availability) |
