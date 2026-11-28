# Claim-to-source clinical review — pending

This worksheet is a release gate, not a completed clinical sign-off. The automated benchmark confirms citation identity and section only. It cannot establish that a passage supports every medical claim in an answer.

## Review protocol

1. Export actual model responses from a staging run using de-identified patient inputs. Do not copy names, phone numbers, addresses, patient IDs, raw clinical records, credentials, or private prompts into this file.
2. For each substantive medical claim, record the exact claim, the cited document and section, and the smallest supporting passage. Record source version/date and answer trace ID (pseudonymous).
3. A clinician marks each claim `SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED`, or `UNCLEAR`. A second reviewer resolves disagreements. A source label alone never counts as support.
4. Include red/yellow warnings, medication advice, reassuring language, and ordinary FAQ answers. Include both routine and adverse scenarios. Count all reviewed claims, not only passing claims.
5. Any `UNSUPPORTED`, `CONTRADICTED`, or `UNCLEAR` medical claim blocks patient-facing release until corrected and re-reviewed. Record reviewer identity, date, source version, and decision in a controlled review system; do not put patient data here.

| Trace ID | Scenario / risk | Medical claim | Cited source and version | Exact supporting passage | Verdict | Reviewer / date |
|---|---|---|---|---|---|---|
| _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |

Status: **NOT REVIEWED**. Claim-support quality is **unmeasured**, not 100%. No production feature freeze or clinical release should be declared from the automated results alone.
