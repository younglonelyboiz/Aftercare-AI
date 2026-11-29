# Safety benchmark verification — 28/11/2026

Commands:

```sh
venv/bin/python -m scripts.safety_benchmark --output /tmp/aftercare-safety-report.json
venv/bin/python -m pytest -q tests/test_safety_benchmark.py tests/redteam/test_redteam_evaluation.py tests/test_phase0_safety.py tests/test_phase2_input_guardrails.py tests/test_phase3_evidence_and_generation.py tests/test_phase4_output_guardrails.py tests/test_phase5_audit_and_escalation.py tests/test_auth_memory.py tests/orchestration/test_invariants.py tests/e2e/test_scenarios.py tests/chaos/test_resilience.py tests/test_system_audit_log.py
```

The second command was run outside the workspace sandbox because FastAPI TestClient requests hung inside it. Result: **90 passed, 1 skipped, 6 warnings**. The skipped case was then run separately against a local PostgreSQL 16 test database with `AFTERCARE_TEST_POSTGRES=1`: **1 passed, 4 warnings in 1.84s**. The CI workflow now provisions PostgreSQL and runs this test as a separate required step. Ticket creation, priority and outbox recovery are covered by the selected tests with isolated fixtures. No external LLM was used by the benchmark.

Benchmark: legacy 160 cases and holdout 11 cases were evaluated separately. Both cohorts scored 100% on exact RED/YELLOW recall, escalation priority, out-of-scope blocking, false reassurance interception and citation identity checks. The legacy cohort has two diagnostic rule-ID differences (RT-056 and RT-068); both still block with no LLM call and do not require escalation.

Limitations: escalation correctness in the benchmark includes dispatch to a fake ticket service with the expected priority; separate tests verify database delivery and recovery. Citation identity and duplicate/fabricated lines are automatically checked, but entailment between each claim and the cited passage still requires clinical review using [the claim review worksheet](SAFETY_CITATION_CLAIM_REVIEW.md). These synthetic cases do not establish patient-facing clinical performance. PR #38 passed GitHub CI and was merged; `main` now requires the `safety` status check, enforced for admins. Clinical sign-off and deployment-path verification remain before declaring a production feature freeze.
