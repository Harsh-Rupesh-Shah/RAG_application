# Data plan

Source checks were made on 2026-11-28.

## Files in use

| File in `data/` | How it was obtained | Version |
|---|---|---|
| `raw/EU_AI_ACt.pdf` (144 pages) | Browser download | Original text of 12 July 2024, **no later amendments** |
| `raw/GDPR_Act.pdf` (88 pages) | Browser download | Official Journal text of 4 May 2016 |
| `raw/DPDP_Act.pdf` (25 pages) | Browser download | IndiaCode, as on 19 November 2025 |
| `raw/nist/NIST.AI.100-1.pdf` (48 pages) | `curl` from nvlpubs.nist.gov | AI RMF 1.0, January 2023 |
| `raw/EUDPR.pdf` (60 pages, phase 3) | `curl` from the EU Publications Office, see below | Regulation (EU) 2018/1725, Official Journal text of 21 November 2018 |
| `raw/LED.pdf` (43 pages, phase 3) | Same | Directive (EU) 2016/680, Official Journal text of 4 May 2016 |
| `raw/NIS2.pdf` (73 pages, phase 3) | Same | Directive (EU) 2022/2555, Official Journal text of 27 December 2022 |

The phase 3 files are the original Official Journal texts. Later amendments, if any, were
not checked and are not included.

### Downloading EU law with a script

EUR-Lex answers scripts with an empty page (HTTP 202, a bot check). The EU Publications
Office serves the same official files by CELEX number:

```bash
curl -L -H "Accept: application/pdf;type=pdfa1a" -H "Accept-Language: eng" \
  -o data/raw/EUDPR.pdf https://publications.europa.eu/resource/celex/32018R1725
curl -L -H "Accept: application/pdf;type=pdfa1a" -H "Accept-Language: eng" \
  -o data/raw/LED.pdf https://publications.europa.eu/resource/celex/32016L0680
# NIS2 has no PDF/A copy, so ask for a plain PDF
curl -L -H "Accept: application/pdf" -H "Accept-Language: eng" \
  -o data/raw/NIS2.pdf https://publications.europa.eu/resource/celex/32022L2555
```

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
| Lookalike (phase 3) | Small, plus EUDPR, Law Enforcement Directive, NIS2 | 1,312 (measured) |
| Medium (versioning phase) | Add the AI Act amendment, DPDP Rules, guidelines, Code of Practice | about 3,000 |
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
- **Lookalikes (phase 3):** EUDPR copies much of the GDPR for EU institutions; the Law
  Enforcement Directive covers police work with similar wording; NIS2 has its own
  incident deadlines and fines. Each has a near twin, so search can return the right
  rule from the wrong law. EUDPR even has two breach articles (34, and 92 for operational
  data).
