# Data

| Folder | In git | Content |
|---|---|---|
| `raw/` | **no** | Source datasets, extracted from the original archives — download them from the sources below (licence terms), then `scripts/load_datasets.py all` |
| `fixtures/` | yes | Seeded validation samples built by `scripts/build_fixtures.py` (used by `npm run validate`) |
| `db/` | no (>100 MB) | Built SQLite database + vectors — download with `scripts/fetch_data.py` or rebuild with `scripts/load_datasets.py all` |
| `uploads/` | never | Private files added to investigations |

## Sources and licences

| Dataset | Path | Licence / terms | Citation |
|---|---|---|---|
| AraFacts (v1 + v2) | `raw/arafacts/AraFacts-master/` | CC BY-NC 4.0 (see its `LICENSE`) | Sheikh Ali et al., *AraFacts*, WANLP 2021 |
| AraStance | `raw/arastance/arastance-main/` | Research data | Alhindi et al., *AraStance*, NLP4IF 2021 |
| SemEval-2025 Task 7 (train/dev) | `raw/semeval2025_task7/` | Shared-task data — check the task organisers' terms before reuse | SemEval-2025 Task 7: Multilingual and Crosslingual Fact-Checked Claim Retrieval |
| AVeriTeC | `raw/averitec/AVeriTeC-main/` | CC BY-NC 4.0 | Schlichtkrull et al., *AVeriTeC*, NeurIPS 2023 Datasets & Benchmarks |

Non-commercial, academic use only. Keep attribution when reusing.

The raw datasets are not redistributed in this repository. Get each one from its authors (links in the citations),
extract it into the path shown above, then build the database with `python -I scripts/load_datasets.py all`.
Tests (`tests/`) and `npm run validate` do not need `raw/`.
