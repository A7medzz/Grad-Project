# Documentation Map

[Project home](../README.md)

This documentation belongs to the project root currently named `testing/`. All local links resolve within that root. The application has not yet been implemented.

## Reading Order

1. [Project plan](product/project-plan.md): what the product must do and its boundaries.
2. [System architecture](architecture/system-architecture.md): how the services and data fit together.
3. [Implementation plan](implementation/implementation-plan.md): tools, phases, evaluation, decisions, and risks.
4. [Master checklist](implementation/README.md): select the current build stage and track its evidence.
5. [Architecture audit](audits/architecture-audit.md): understand remaining gaps and readiness.

## Document Responsibilities

| Document | Maintains |
|---|---|
| Root `README.md` | Entry point, short overview, actual setup/status, current folder layout |
| `product/project-plan.md` | Main/optional scope, user needs, functional behavior, source and interpretation boundaries |
| `architecture/system-architecture.md` | Service/data/API contracts, versioning, authorization, workflow and runtime design |
| `implementation/implementation-plan.md` | Technology recommendations, P0–P6, E1–E15, SP1–SP5, DEC-01–DEC-17, ownership, and risks |
| `implementation/README.md` | Master checklist and current build progress |
| `implementation/stages/01-*.md` through `10-*.md` | Concrete design/build/check tasks and completion evidence |
| `audits/architecture-audit.md` | Dated review findings and verification records |

The product plan defines required behavior. The architecture proposes its implementation. The implementation plan owns the decision/evaluation registries; stage checklists reference those registries rather than silently selecting different technologies. An audit records findings rather than overriding scope.

## Naming and Organization

- Use lowercase kebab-case for document and directory names.
- Use `README.md` for project/folder entry points.
- Keep numeric prefixes on stage files to preserve their stable sequence.
- Use relative links and explicit document titles.
- Keep actual and planned directory structures distinguishable.
- Add implementation modules with their phases rather than creating empty application placeholders.
- Research-method and evaluation requirements remain part of the plan; literature collections and paper assets are supplied separately by the owner.

## Identifier Conventions

| Prefix | Meaning | Owner |
|---|---|---|
| F01–F09 | Nine main capabilities | Product plan; architecture traceability table |
| P0–P6 | Delivery phases | Implementation plan section 11 |
| Stage 01–10 | Detailed build work packages | Master checklist and stage files |
| E1–E15 | Main capability evaluations | Implementation plan section 9 |
| U1/U2, H1 | Usability and hosted/local comparisons | Implementation plan section 9 |
| SP1–SP5 | Feasibility experiments | Implementation plan section 7 |
| DEC-01–DEC-17 | Decisions and their needed-by points | Implementation plan section 13 |
| Axx / Oxx | Addressed/open audit findings | Architecture audit |

Stages and phases are different views of the same build. For example, P1 includes stages 02–03, while stage 09 is delivered incrementally across multiple phases.

## Maintaining the Plan

1. Record product-scope changes in the product plan and update affected feature mappings.
2. Record selected decisions and supporting evidence in the implementation plan.
3. Update architecture contracts when an agreed implementation choice changes behavior.
4. Update affected stage tasks; attach demonstrations, test results, or measured runs before marking them complete.
5. Update the root README when actual implementation/setup/status changes.
6. Date audit follow-ups and distinguish past verification counts from fresh checks.

Keep recommendations, approved decisions, implemented behavior, and validated results distinct. Completing this documentation organization does not complete the application foundation.
