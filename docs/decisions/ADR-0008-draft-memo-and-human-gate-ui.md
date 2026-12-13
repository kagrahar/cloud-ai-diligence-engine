# ADR-0008: Draft Memo UI with External Human Gate

- Status: Accepted for M7
- Date: 2026-12-12

## Context

M7 requires case creation, evidence review, scenario comparison, human review, and Markdown/DOCX export without implying that the system can approve vendor, budget, or design decisions.

## Decision

Use Streamlit as a local presentation and review application. Keep memo/export logic in the reporting package. Render every export as DRAFT unless an immutable human approval matches case and version.

## Consequences

- The UI can download local Markdown/DOCX drafts.
- The UI cannot synthesize or bypass human approval.
- PDF export and live upload flows remain outside M7's smallest vertical slice.
