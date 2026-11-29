# An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection

An Arabic–English investigation platform for journalists and fact-checkers, with a simplified experience for the general public.

**Project root:** this folder, currently named `testing/`  
**Stage:** P0 — technical design and feasibility  
**Application implementation:** Not started  
**Plan version:** 1.1 — 29 November 2026

## Start Here

| Document | Purpose |
|---|---|
| [Project plan](docs/product/project-plan.md) | Complete product scope, feature boundaries, sources, workflows, and research direction |
| [System architecture](docs/architecture/system-architecture.md) | Components, runtime responsibilities, data model, APIs, provenance, and failure behavior |
| [Implementation plan](docs/implementation/implementation-plan.md) | Technology recommendations, phases, experiments, evaluation, ownership, decisions, and risks |
| [Master build checklist](docs/implementation/README.md) | Progress tracking and links to all ten detailed build stages |
| [Architecture audit](docs/audits/architecture-audit.md) | Findings, remaining uncertainties, and readiness assessment |
| [Documentation map](docs/README.md) | Reading order, naming conventions, and maintenance rules |

## Main Capabilities

| ID | Capability |
|---|---|
| F01 | Bilingual semantic search across Arabic and English material |
| F02 | Article URL, pasted-text, and text-based PDF submission |
| F03 | Source-grounded summaries and editable factual claims |
| F04 | Previous fact-check retrieval with contextual differences |
| F05 | Evidence-assisted claim assessment and human review |
| F06 | Same-event coverage comparison |
| F07 | Audience sentiment, decision-relative stance, and cited reasons |
| F08 | Saved investigations, notes, review history, and sourced reports |
| F09 | Bilingual investigation chatbot |

Misinformation detection is evidence-assisted: the platform investigates factual claims, exposes contradictions and context mismatches, and reports insufficient evidence explicitly. AI findings, historical verdicts, and human conclusions remain distinct.

Audience analysis describes reactions in a collected sample. Its sentiment or support/opposition does not establish a claim's truth. Social sources supplement the core investigation, which remains usable when those sources are unavailable.

## Delivery Sequence

| Phase | Working result |
|---|---|
| P0 | Foundation decisions, first-flow contracts/screens, and feasibility checks |
| P1 | Private investigation creation, content intake, and original/extracted document inspection |
| P2 | Bilingual search and contextual historical-check matching |
| P3 | Complete evidence investigation, reviewer conclusion, cited chat, and report export |
| P4 | Cited same-event coverage comparison |
| P5 | Real automatic reaction collection, separate sentiment/stance, and reasons |
| P6 | Simplified public experience, full validation, deployment, and recovery |

P4/P5 can develop independently once shared services exist; their chat/report integration uses P3 interfaces. Full product completion includes all nine capabilities. Detailed dependencies and acceptance criteria live in the implementation plan.

## Immediate Next Work

Open [Stage 01 — Technical Design](docs/implementation/stages/01-technical-design.md).

1. Confirm the foundation stack and identity/session integration.
2. Finalize initial tables, API examples, input limits, and job/revision behavior.
3. Sketch the first Arabic/English screens.
4. Check the local runtime and representative input material.
5. Build the first complete flow:

> Sign in → create an investigation → submit text/URL/PDF → inspect extracted content → open the source passage/page → reopen saved work.

The first implementation milestone does not require every future model, social provider, or hosting choice to be settled.

## Current Project Layout

```text
testing/                         # Application/documentation root
├── README.md
└── docs/
    ├── README.md
    ├── product/
    │   └── project-plan.md
    ├── architecture/
    │   └── system-architecture.md
    ├── implementation/
    │   ├── README.md
    │   ├── implementation-plan.md
    │   └── stages/
    │       └── 01-*.md … 10-*.md
    └── audits/
        └── architecture-audit.md
```

Future application directories are specified in implementation-plan section 10 and will be created when their phases begin. Documentation links resolve within this root, so the folder can be moved as a unit.

## Status and Setup

The project currently contains planning documents. Runnable setup, dependency manifests, environment templates, and test commands will be added with implementation.

Use these status definitions:

- **Planned:** implementation has not started.
- **In progress:** active design or implementation work is underway.
- **Implemented:** functionality exists; validation may remain.
- **Validated:** evidence shows the documented acceptance criteria were met.

Stack/model recommendations and numerical targets remain proposals until the relevant decision or evaluation is recorded. The decision register is maintained in implementation-plan section 13.
