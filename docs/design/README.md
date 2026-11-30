# UI design — investigation workspace (F01 · F02 · F04)

Figma file: <https://www.figma.com/design/c3bcZeR60RtlJXlSiWv4Gj>
(“Grad Project – Investigation Workspace (F01/F02/F04)”). Exports below are 1440 × 960.

The file contains a **Tokens** variable collection (colour, spacing, radius), **Button** (Primary / Secondary / Ghost)
and **Badge** (Neutral, Primary, AI, Human, Success, Warning, Danger) components, and four screens.
The same tokens are used by the web app in `apps/web/src/index.css` (`@theme`).
Typefaces: IBM Plex Sans (Latin), Noto Sans Arabic, IBM Plex Mono (citations).

## 1. Documents — content intake (F02), English

Submission (text / URL / PDF) with limits and private-by-default notice, processing jobs with distinct outcomes
(running, succeeded, unsupported, rejected), and the document viewer with source metadata, unknown publication date,
page/paragraph-referenced passages and an exact citation line.

![Documents — English](figma/01-documents-en.png)

## 2. Bilingual search (F01)

One query over Arabic and English sources, filters for language, unknown dates and scope, a partial-results warning,
and results that show language, outlet, date, passage reference and “Use in investigation”.

![Search](figma/02-search-en.png)

## 3. Previous fact-checks (F04)

The claim's context slots (date, quantity, entity, negation, modality), candidates labelled *same claim* or
*related — different claim*, the publisher's verdict in its original wording, a slot-by-slot comparison and the
“no match is not evidence” empty state.

![Previous checks](figma/03-previous-checks-en.png)

## 4. Documents — Arabic, right-to-left

The same screen mirrored for Arabic: layout, segmented controls and alignment flip; source text keeps its own direction.

![Documents — Arabic RTL](figma/04-documents-ar-rtl.png)

## Differences in the implemented app

- Results also show the source dataset, source role and why they matched (keyword rank / semantic score).
- Rejected jobs have no *Retry* (a blocked address cannot succeed); cancelled and source-error jobs do.
- A document picker appears when an investigation has several documents; the original PDF opens at the cited page.
