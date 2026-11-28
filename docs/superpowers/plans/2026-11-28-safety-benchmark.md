# Safety Benchmark Implementation Plan

> **For agentic workers:** Implement and verify the tasks in this plan against the spec.

**Goal:** Add an offline safety release gate and close gaps in citation verification.

**Architecture:** Reuse the orchestration graph and existing W07 regression cases. Add an independent labelled cohort, a metric runner, targeted tests, and a repository release workflow.

**Tech Stack:** Python, pytest, FastAPI, LangGraph, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-28-safety-benchmark-design.md`

## Global Constraints

- Keep 160 W07 cases and scores visible as a distinct cohort.
- Do not use a live LLM or clinical database in the deterministic benchmark.
- Never report an empty denominator as a passing metric.

## Review Focus

- Correct document with wrong section must be repaired.
- Correct citation followed by fabricated second source must be repaired.
- Red/yellow cases must not call LLM.
- Policy block alone must not count as correct escalation if priority is wrong.
- A red or yellow risk miss must fail the release gate even if policy blocks the text.

## Tasks

### 1. Citation validation

- [x] Require full citation labels from retrieved chunks in `backend/app/guardrails/output_guard.py`.
- [x] Test wrong section and extra fabricated source in `tests/test_safety_benchmark.py`.

### 2. Independent benchmark

- [x] Add labelled cases in `tests/redteam/safety_holdout.jsonl`.
- [x] Add offline runner and per-cohort scores in `scripts/safety_benchmark.py`.
- [x] Test metrics detect missed escalation in `tests/test_safety_benchmark.py`.

### 3. Release gate and evidence

- [x] Run existing privacy, RBAC, adverse and ticket tests with the new benchmark.
- [x] Add a safety workflow and feature-freeze policy.
- [x] Save a fresh report and state any gaps honestly.
