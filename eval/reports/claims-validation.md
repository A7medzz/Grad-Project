# F03 / F04 validation — 2026-12-09 02:09

Development measurements on the dataset database. Automatic integrity checks only; human faithfulness and
coverage ratings (E3/E10) are still required before any quality claim.

## Part A — F04 context decisions on perturbed archive claims

Each archived claim (AraFacts AR, AVeriTeC EN) is changed in one slot. *Correct* = unchanged → same claim;
perturbed → related — different claim. `old` = matcher before this change.

| Case | n | new | old | new AR | new EN |
|---|---|---|---|---|---|
| unchanged | 600 | 63.3% | 63.3% | 67.3% | 59.3% |
| negation | 600 | 100.0% | 100.0% | 100.0% | 100.0% |
| hedged | 600 | 98.8% | 98.8% | 99.7% | 98.0% |
| country | 111 | 77.5% | 77.5% | 87.0% | 61.9% |
| year | 55 | 100.0% | 100.0% | 100.0% | 100.0% |
| quantity | 131 | 95.4% | 95.4% | 87.2% | 98.9% |

Equivalent expressions (AR↔EN entity, scaled numbers) not reported as contradictions: new 100.0%, old 100.0% (6 hand-made pairs).

## Part B — F03 summaries and claims

Generator: `qwen2.5:7b` via ollama (ok).

| Measure | extractive (all) | LLM (all) | LLM AR | LLM EN |
|---|---|---|---|---|
| documents | 12 | 12 | 6 | 6 |
| claims proposed by generator | 69 | 64 | 38 | 26 |
| claims kept (span located) | 69 | 63 | 37 | 26 |
| located rate | 100.0% | 98.4% | 97.4% | 100.0% |
| claims / document | 5.75 | 5.25 | 6.17 | 4.33 |
| rewrites rejected (new number) | 0 | 7 | 1 | 6 |
| claims with words not in source | 0 | 42 | 33 | 9 |
| summary statements kept / raw | 42 | 42 | 24 | 18 |
| statements with numbers not in source | 0 | 2 | 0 | 2 |
| seconds / document | 0.02 | 18.76 | 22.99 | 14.52 |
| seconds / chunk | 0.01 | 16.08 | 17.24 | 14.52 |
| fallback chunks (LLM error) | 0 | 0 | 0 | 0 |

LLM span matches: {'exact': 37, 'normalized': 1, 'fuzzy': 25} · kinds: {'factual': 62, 'opinion': 1, 'unverifiable': 0} · output tokens: 9559
Extractive kinds: {'factual': 69, 'opinion': 0, 'unverifiable': 0}

## Examples (LLM)

**رئيس بورما يقوم بزيارة تاريخية إلى الولايات المتحدة**

- summary: بورما يعتزم زيارة واشنطن في مايو.
- summary: الولايات المتحدة تدرس تغيير اسم بورما إلى ميانمار.
- summary: زيارته الأولى لزعيم بورما إلى واشنطن منذ 1966.
- claim (factual, span fuzzy · words not in source: يقوم): ثين شين يقوم بزيارة تاريخية إلى واشنطن.
- claim (factual, span fuzzy · words not in source: سيقابله): ثين شين سيقابله أوباما في البيت الأبيض.
- claim (factual, span normalized · words not in source: أول, يزور): ثين شين هو أول زعيم بورمي يزور واشنطن منذ 1966.
- claim (factual, span fuzzy · words not in source: زيارته): زيارته تثير الجدل بسبب العنف ضد الروهينجيا.

**How is  lockdown partly responsible for excess deaths in the US ?**

- summary: As of October 15, 216,025 deaths from COVID-19 have been reported in the United States.
- summary: Excess deaths have been used to estimate the impact of the pandemic, particularly when there are questions about underascertainment of deaths directly attributable to the event.
- summary: An estimated 299,028 excess deaths occurred in the United States from late January through October 3, 2020, with two-thirds attributed to COVID-19.
- claim (factual, span exact): As of October 15, 216,025 deaths from coronavirus disease 2019 (COVID-19) have been reported in the United States.
- claim (factual, span exact): The number of deaths from coronavirus disease 2019 (COVID-19) reported in the United States might underestimate the total impact of the pandemic on mortality.
- claim (factual, span exact): An estimated 299,028 excess deaths have occurred in the United States from late January through October 3, 2020, with two-thirds of these attributed to COVID-19.
- claim (factual, span exact): The largest percentage increases in excess deaths were seen among adults aged 25–44 years and among Hispanic or Latino (Hispanic) persons.

