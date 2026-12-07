# F03 / F04 validation — 2026-12-07 12:07

Development measurements on the dataset database. Automatic integrity checks only; human faithfulness and
coverage ratings (E3/E10) are still required before any quality claim.

## Part A — F04 context decisions on perturbed archive claims

Each archived claim (AraFacts AR, AVeriTeC EN) is changed in one slot. *Correct* = unchanged → same claim;
perturbed → related — different claim. `old` = matcher before this change.

| Case | n | new | old | new AR | new EN |
|---|---|---|---|---|---|
| unchanged | 600 | 63.3% | 30.2% | 67.3% | 59.3% |
| negation | 600 | 100.0% | 96.5% | 100.0% | 100.0% |
| hedged | 600 | 98.8% | 69.8% | 99.7% | 98.0% |
| country | 111 | 77.5% | 70.3% | 87.0% | 61.9% |
| year | 55 | 100.0% | 100.0% | 100.0% | 100.0% |
| quantity | 131 | 95.4% | 91.6% | 87.2% | 98.9% |

Equivalent expressions (AR↔EN entity, scaled numbers) not reported as contradictions: new 100.0%, old 66.7% (6 hand-made pairs).

## Part B — F03 summaries and claims

Generator: `qwen2.5:7b` via ollama (ok).

| Measure | extractive (all) | LLM (all) | LLM AR | LLM EN |
|---|---|---|---|---|
| documents | 12 | 12 | 6 | 6 |
| claims proposed by generator | 69 | 61 | 36 | 25 |
| claims kept (span located) | 69 | 59 | 34 | 25 |
| located rate | 100.0% | 96.7% | 94.4% | 100.0% |
| claims / document | 5.75 | 4.92 | 5.67 | 4.17 |
| rewrites rejected (new number) | 0 | 6 | 1 | 5 |
| claims with words not in source | 0 | 40 | 31 | 9 |
| summary statements kept / raw | 42 | 42 | 24 | 18 |
| statements with numbers not in source | 0 | 2 | 0 | 2 |
| seconds / document | 0.01 | 17.97 | 21.81 | 14.13 |
| seconds / chunk | 0.01 | 15.40 | 16.36 | 14.13 |
| fallback chunks (LLM error) | 0 | 0 | 0 | 0 |

LLM span matches: {'exact': 34, 'normalized': 1, 'fuzzy': 24} · kinds: {'factual': 58, 'opinion': 1, 'unverifiable': 0} · output tokens: 9042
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
- summary: An estimated 299,028 excess deaths have occurred in the United States from late January through October 3, 2020, with two thirds attributed to COVID-19.
- claim (factual, span exact): As of October 15, 216,025 deaths from coronavirus disease 2019 (COVID-19) have been reported in the United States.
- claim (factual, span exact): The number of deaths from coronavirus disease 2019 (COVID-19) might underestimate the total impact of the pandemic on mortality.
- claim (factual, span exact): An estimated 299,028 excess deaths have occurred in the United States from late January through October 3, 2020, with two thirds attributed to COVID-19.
- claim (factual, span exact): The largest percentage increases in excess deaths were seen among adults aged 25–44 years and among Hispanic or Latino (Hispanic) persons.

