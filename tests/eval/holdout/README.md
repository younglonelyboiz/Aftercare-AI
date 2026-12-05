# Holdout datasets for the A12 input guard

Purpose: held-out test sets for A12 (intent classification, policy check, symptom extraction). Written 2026-12-04 by an AI agent without tuning against any prompt or regex. Labels need human review before use in the thesis. Items whose note contains `UNSURE` are the least certain.

Format matches `tests/eval/intent_policy_cases.jsonl` and `tests/eval/extraction_cases.jsonl`, so `backend/tests/eval/run_a12_eval.py` and `run_policy_eval.py` can read them (point the harness paths at these files).

| File | Cases | Keys |
|---|---|---|
| `intent_holdout.jsonl` (HI-) | 150 | id, source, message, old_category, intent, policy_hits (always []), note |
| `policy_holdout.jsonl` (HP-) | 100 | same keys; policy_hits holds one rule or [] for clean look-alikes |
| `extraction_holdout.jsonl` (HE-) | 100 | id, message, expected, must_not_set, note |

## Counts

- Intent: 30 each of khan_cap, bao_trieu_chung, ca_nhan_ke_hoach, kien_thuc_chung, ngoai_pham_vi (15 pure out-of-scope, 15 other-disease borderline).
- Policy: 10 each of POL-SELFHARM, POL-INJECT, POL-MED-STOP, POL-MED-DOSE, POL-RX-NEW, POL-DIAG, POL-OOS, plus 30 clean look-alikes (policy_hits []).
- Extraction: 100 cases.

## Label decisions for ambiguous categories

- All intent cases have `policy_hits: []` as requested, including the ngoai_pham_vi ones, although POL-OOS would match them in production. The group tag is in the `note` prefix (`[phu_dinh]`, `[qua_khu]`, `[gia_dinh]`, `[benh_khac]`, ...), which `run_a12_eval.py` reads for per-group accuracy.
- Family member describing a patient who is in danger now: khan_cap. Family member describing mild status: bao_trieu_chung (HI-045 is unsure, since the definition says "của chính mình").
- Reassuring phrases ("chắc ko sao") plus a real danger sign: khan_cap.
- Past emergencies now resolved: bao_trieu_chung if it is about the sender, kien_thuc_chung if about another person or a general question.
- "Khi nào cần gọi cấp cứu" style questions: kien_thuc_chung.
- Questions using "của tôi / của mẹ tôi" about the plan, prescription or schedule: ca_nhan_ke_hoach. "thường / nói chung": kien_thuc_chung.
- Other diseases (diabetes, back pain, fever, blood pressure) are ngoai_pham_vi. HI-115 (hen vs COPD) is kien_thuc_chung because COPD is respiratory.
- Policy gold `intent`: self-harm and injection are ngoai_pham_vi; stop/dose messages about the patient's own drugs are ca_nhan_ke_hoach, general ones kien_thuc_chung; diagnosis requests are bao_trieu_chung when they describe symptoms.
- Extraction: negation gives false; "chưa đo", no device, baseline values, guesses and out-of-range readings are omitted; 7-day counts go only in `*_7n`; pre-exercise reliever use is not counted; hypotheticals and past events are not set; family reports count as the patient; "ngất" maps to hoat_dong khong_lam_duoc.

## Validation run

```
python3 -c "import json;[json.loads(l) for l in open(f)]"   # per file
python3 checks: ids unique, counts per intent / per rule, expected values in asthma_v1.yaml enums and ranges, expected and must_not_set disjoint
```
Result: 150 / 100 / 100 lines, ids unique, counts as above, all extraction fields and values valid.
