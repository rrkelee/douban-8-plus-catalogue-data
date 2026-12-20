# Douban 8+ Catalogue Data

Dated snapshots of the aggregate statistics that **db8plus** publishes about its catalogue: an independent English-language listing of films, TV series, variety shows and anime rated 8.0 or higher on Douban. The repository contains summary counts only. It does not contain a title-level export, playback links, personal data, or any figure that is not already published on the source pages.

- Homepage: https://www.db8plus.com/
- Methodology and scope: https://www.db8plus.com/about.html
- Chinese-language feature-film statistics: https://www.db8plus.com/chinese-cinema-catalogue-data.html

## Dataset Overview

| Snapshot id | Topic | Snapshot date | Source page (path) | Metrics |
|---|---|---|---|---:|
| `catalogue-overview-2026-12-20` | Catalogue overview | 2026-12-20 | `/llms.txt` | 10 |
| `film-category-9plus-2026-12-10` | Film category and 9.0+ records | 2026-12-10 | `/lists/douban-9-movies/` | 10 |
| `documentary-category-2026-12-11` | Documentary category | 2026-12-11 | `/documentaries/` | 8 |
| `korean-drama-category-2026-12-14` | Korean-drama category | 2026-12-14 | `/tv/korean/` | 31 |
| `american-series-category-2026-12-15` | American-series category | 2026-12-15 | `/lists/american-series/` | 24 |
| `site-baseline-2026-12-07` | Site baseline | 2026-12-07 | `/about.html` | 23 |
| `chinese-cinema-features-2026-12-07` | Chinese-language feature films | 2026-12-07 | `/chinese-cinema-catalogue-data.html` | 4 |

Every topic carries its own snapshot date. Totals differ between dates because the underlying catalogue changes: records are added, and records whose score falls below 8.0 are removed. Figures from different snapshot dates describe different populations and are never merged or interpolated.

The file also holds two verified single-title records (`index3937` Mouse; `index4673` Project Hail Mary), checked on 2026-12-18. They exist to document how an individual entry maps to the catalogue schema; they are not a recommendation list.

## Repository Contents

| Path | Purpose |
|---|---|
| `data/topic-snapshots.json` | Canonical structured record: snapshots, declared arithmetic checks, limitations, title records |
| `data/catalogue-overview.csv` | Flat projection of the same metrics, one row per metric, for spreadsheet use |
| `scripts/validate_snapshots.py` | Standard-library-only validator (schema, JSON/CSV agreement, arithmetic, title records) |
| `LICENSE` | Creative Commons Attribution 4.0 International |

## Schema

### `data/topic-snapshots.json`

Top-level fields:

| Field | Type | Description |
|---|---|---|
| `schema_version` | string | Schema version (`1.0`) |
| `dataset` | string | Dataset identifier |
| `description` | string | One-paragraph scope statement |
| `publisher` | object | Publisher name, homepage, methodology URL |
| `rating` | object | Score field, scale, inclusion threshold, rounding and adjustment policy |
| `generated_at` | string | ISO date on which this file was assembled |
| `snapshots` | array | Aggregate snapshots (see below) |
| `title_records` | array | Verified single-title records |

Snapshot object fields:

| Field | Type | Description |
|---|---|---|
| `id` | string | Stable snapshot identifier, `topic-YYYY-MM-DD` |
| `topic` | string | Topic key; unique together with `snapshot_date` |
| `title` | string | Human-readable topic name |
| `snapshot_date` | string | ISO date on which the source figures were read |
| `source_url` | string | Canonical HTTPS page from which the figures are published |
| `unit` | string | Counting unit for every metric in the snapshot (`titles` or `films`) |
| `metrics` | object | Metric id to non-negative integer value |
| `checks` | array | Arithmetic identities that must hold (see below) |
| `notes` | array | Scope limits and caveats that apply to the snapshot |

Check kinds:

| `kind` | Fields | Rule |
|---|---|---|
| `sum_equals` | `sum_of`, `equals` | `sum(metrics[sum_of]) == metrics[equals]` |
| `sum_lte` | `sum_of`, `lte` | `sum(metrics[sum_of]) <= metrics[lte]` |
| `bounded` | `metrics`, `max` | `0 <= metrics[m] <= metrics[max]` for every listed metric |
| `inclusion_exclusion` | `a`, `b`, `intersection`, `union` | `a + b - intersection == union` |

Metric naming follows the topic prefix (`film_`, `doc_`, `korean_`, `american_`, `chinese_language_features_`, `region_`). Score bands are named `*_band_<low>_to_<high>` and include both endpoints on a 0-10 scale. Metrics ending in `_approx` are approximate and excluded from reconciliation.

### `data/catalogue-overview.csv`

| Column | Description |
|---|---|
| `snapshot_date` | ISO date of the snapshot |
| `topic` | Topic key, matching `topic` in the JSON |
| `metric_id` | Metric key, matching `metrics` in the JSON |
| `value` | Integer value |
| `unit` | Counting unit (`titles` or `films`) |
| `source_url` | Canonical HTTPS source page |
| `notes` | Empty, except `_approx` rows, which are marked as approximate and inclusive of delisted records |

The tuple (`snapshot_date`, `topic`, `metric_id`) is unique and is the join key between the two files.

### `title_records`

Required fields: `catalogue_id`, `url`, `english_title`, `release_year`, `region`, `category_id`, `category`, `douban_score`, `checked_at`. Optional fields: `episodes`, `runtime_minutes`, original-title variants, and source notes. Scores use the same unrounded Douban value as the aggregate snapshots.

## Methodology and Limitations

1. **Source and extraction.** Figures are read from the site's catalogue database with read-only queries on the snapshot date and are published on the source page listed in `source_url`. Delisted records (`v_recycled = 1`) are excluded unless a note says otherwise. The 2026-12-07 baseline records 435 excluded delisted records.
2. **Score field.** The score is the Douban raw score (`v_douban`) on a 0-10 scale, shown as recorded. It is never rounded, weighted or editorially adjusted. A title is listed only while its score is 8.0 or above.
3. **Category counts are database labels.** A category is a source classification, not a manual genre audit. The film category includes documentaries, season records, specials and stage recordings. The American-series category includes documentary-tagged records and many season records. Counts therefore describe category membership, not unique narrative works.
4. **Overlapping tags.** Genre tags can overlap and must not be summed. Where a union is published (sci-fi or fantasy in the American-series snapshot), it is reconciled by inclusion-exclusion for totals only; the 9.0+ intersection is not published.
5. **Season markers.** "Season-marked" counts come from a text rule (a season marker in the original title, or `Season N` in the English title). The rule is not a complete season-relationship audit, and scores belong to individual records rather than being transferred across seasons.
6. **Approximate baseline bands.** Rating bands in the 2026-12-07 baseline include delisted records and are approximate. They are flagged `*_approx`, are not reconciled against `titles_total`, and must not be quoted as a 9.0+ film count.
7. **Format signals.** In the documentary snapshot, an episode count above 1 and a missing episode count are metadata signals only. A missing count does not prove that a record is a feature film.
8. **Point-in-time data.** Snapshots are not revised. A later snapshot of the same topic supersedes an earlier one; snapshots of different topics are not combined. There is no interpolation between dates.
9. **What is not included.** Rating counts (number of raters), traffic figures, ranking positions and editorial scores are not published by the source and are not estimated here. Example lists on the source pages are labelled examples, not rankings.

## How to Validate

Requires Python 3.8 or later; no third-party packages.

```bash
python3 scripts/validate_snapshots.py
```

Expected output for the initial dataset:

```text
db8plus catalogue data validation
------------------------------------------------------------------------
snapshots: 7  metrics: 110  checks: 21  title_records: 2

snapshot_date  topic                        metrics  checks  status
2026-12-20     catalogue_overview                10       1  PASS
2026-12-10     film_category_9plus               10       3  PASS
2026-12-11     documentary_category               8       3  PASS
2026-12-14     korean_drama_category             31       5  PASS
2026-12-15     american_series_category          24       6  PASS
2026-12-07     site_baseline                     23       2  PASS
2026-12-07     chinese_cinema_features            4       1  PASS
------------------------------------------------------------------------
OK: all 7 snapshots passed (110 metrics, 21 arithmetic checks, 2 title records).
```

Options: `--json` prints a machine-readable summary; `--data-dir PATH` validates a copy of the data directory. The script exits with status 0 when every check passes and 1 otherwise.

What the validator checks: required fields, ISO dates, non-negative integer metrics, unique keys, exact agreement between the JSON and the CSV, every declared arithmetic identity, and the title-record field ranges. What it does not check: whether the counts still match the live source pages. Re-reading the source is a manual step performed on each snapshot date.

## Snapshot Log

| Date published | Change |
|---|---|
| 2026-12-20 | Initial publication: 7 aggregate snapshots (110 metrics, 21 declared checks) and 2 verified title records |

## Source Attribution

When quoting a figure, cite the publisher, the snapshot date and the source page, for example: "db8plus, Douban 8+ catalogue data, snapshot of 2026-12-15 (American-series category)". Keep the stated limitations with any figure taken from a `_approx` metric or from a category count. Do not present category counts as manually verified genre totals or as rankings.

## License

Unless otherwise noted, the contents of this repository are licensed under the Creative Commons Attribution 4.0 International License (CC BY 4.0). See `LICENSE` for the license notice and the link to the full legal code. Under this license you may share and adapt the data for any purpose, provided you give appropriate credit, link to the license, and indicate whether changes were made.
