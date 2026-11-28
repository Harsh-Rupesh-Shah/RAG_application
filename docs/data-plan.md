# Data plan

Source checks were made on 2026-11-28.

## Files in use (phase 1)

| File in `data/` | How it was obtained | Version |
|---|---|---|
| `raw/EU_AI_ACt.pdf` (144 pages) | Browser download | Original text of 12 July 2024, **no later amendments** |
| `raw/GDPR_Act.pdf` (88 pages) | Browser download | Official Journal text of 4 May 2016 |
| `raw/DPDP_Act.pdf` (25 pages) | Browser download | IndiaCode, as on 19 November 2025 |
| `raw/nist/NIST.AI.100-1.pdf` (48 pages) | `curl` from nvlpubs.nist.gov | AI RMF 1.0, January 2023 |

File names must match `DOCUMENTS` in `src/regassist/parse.py`.

## Sources

| Source | Where | Status of our check |
|---|---|---|
| EU AI Act, Regulation (EU) 2024/1689 | [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32024R1689) | Automated fetch got an empty response. Download in a browser |
| AI Omnibus (amends the AI Act) | [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ:L_202601744) | Link taken from the Commission page; not opened |
| GDPR, Regulation (EU) 2016/679 | [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng) | Automated fetch got an empty response. Download in a browser |
| India DPDP Act 2023 and Rules 2025 | [meity.gov.in](https://www.meity.gov.in/) or [indiacode.nic.in](https://www.indiacode.nic.in/) | Automated fetch refused (403). Download in a browser; reuse terms unchecked |
| Prohibited AI practices guidelines | [Commission page](https://digital-strategy.ec.europa.eu/en/library/commission-publishes-guidelines-prohibited-artificial-intelligence-ai-practices-defined-ai-act) | Page read; PDF not fetched. Non-binding |
| General-purpose AI scope guidelines | [Commission page](https://digital-strategy.ec.europa.eu/en/library/guidelines-scope-obligations-providers-general-purpose-ai-models-under-ai-act) | Page read; PDF not fetched |
| General-Purpose AI Code of Practice | [Commission page](https://digital-strategy.ec.europa.eu/en/policies/contents-code-gpai) | Page read; chapters not fetched |
| NIST AI RMF 1.0 | [PDF](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf) | Download works. NIST says it is being revised |
| NIST Generative AI Profile | [DOI](https://doi.org/10.6028/NIST.AI.600-1) | Not fetched |
| NIST SP 800-61 Rev. 3 | [PDF](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf) | Landing page read; PDF not fetched |

## Reuse terms

- Commission website content owned by the EU is
  [CC BY 4.0](https://digital-strategy.ec.europa.eu/en/pages/legal-notice). That notice
  covers that website; EUR-Lex terms are unchecked.
- NIST [allows reuse](https://www.nist.gov/copyrights-disclaimers) of its public
  information with credit; some content by outside authors may be copyrighted.
- Downloaded files stay in `data/`, which git ignores. Do not republish them.

## Stages

| Stage | Documents | Rough chunks |
|---|---|---|
| Small (phases 1-2) | AI Act, GDPR, DPDP Act, NIST AI RMF | 795 (measured) |
| Medium (phases 3-5) | Add the amendment, DPDP Rules, guidelines, Code of Practice | about 3,000 |
| Large (phase 6 on) | Add more NIST publications, further guidance and related laws | about 10,000 |

Medium and large chunk counts are estimates.

## Why this data is hard (useful for learning)

- **Versions:** the Commission
  [reports](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai)
  that the AI Omnibus entered into force on 27 July 2026 and that some obligations now
  apply at later dates. Retrieval must know which text is current.
- **Authority:** binding law and non-binding guidance must be labelled differently.
- **Cross-references:** articles point to other articles and annexes.
- **Definitions:** a term defined in one article changes the meaning elsewhere.
- **Exact identifiers:** "Article 6(2)" and "Annex III" need keyword search.
