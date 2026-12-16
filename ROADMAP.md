# Roadmap

What we plan to build next for EU Tech Compass, and why. Based on a review of other European-alternatives
directories in December 2026. They list thousands of consumer and SaaS tools; this site stays deliberately
narrower: business IT and cybersecurity procurement, regulation (NIS2, DORA, CRA, Data Act, SEAL levels),
public-sector policy and sourced deep dives, with a source for every claim.

Status: **now** (in progress), **next**, **later**, **done**. Suggestions are welcome as GitHub issues.

## Trust and data quality

| Status | Item |
|---|---|
| next | **Three separate checks per company:** legal seat, control (ownership) and hosting, each Yes / Partly / Unknown with a dated source. Makes the classification explainable step by step. |
| next | **Source type per fact:** company register, annual report, regulator, or the vendor's own claim, plus a "last checked" date on every entry. |
| next | **Procurement fields per company:** certifications (ISO 27001, BSI C5, SecNumCloud, ENS), data processing agreement and standard contractual clauses available, public sub-processor list, data export and exit terms. |
| done | **Database log** of additions, removals, ownership changes and corrections on its own page (`changes.html`), also as JSON. |

## Tools for buyers

| Status | Item |
|---|---|
| later | **Stack check:** paste a list of suppliers, see dependencies and European options, export the result as a tender annex. Runs only in the browser. |
| later | **Alternatives per capability** in the guides (for example compute, object storage and databases instead of "AWS"), each with a "check before switching" note. |
| later | **Shareable comparison and shortlist export** for the existing compare feature. |
| later | **Cloud Sovereignty Framework mapping** per company: which SEAL criteria are evidenced and which are not checked. |

## Reach and reuse

| Status | Item |
|---|---|
| done | **Open data:** a stable, versioned JSON API (`api/v1/`, CC BY 4.0) and a "Listed on EU Tech Compass" badge for listed companies (`open-data.html`). |
| later | **Community lists:** propose the site to curated lists of European technology, following each list's contribution rules (first candidate: the "Related Reading" section of awesome-eu-infra, contributions via Codeberg). |
| later | **Newsletter** built from the RSS feed of "What's new" (hosted European service or self-hosted). |
| later | **More deep dives** ("How European is …?": AWS European Sovereign Cloud, Microsoft sovereign cloud, SAP) and **migration guides**. |
| done | Deep dives section, AI-search optimisation (Article markup, llms.txt questions, IndexNow script), maintainer wiki and segment-based translation workflow. |

## What we deliberately do not do

- Paid listings, sponsored placements or affiliate links. Inclusion stays free and editorial.
- An AI chat box on the site.
- Consumer apps outside business IT, unless relevant to organisations.
