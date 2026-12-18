# Roadmap

What we plan to build next for EU Tech Compass, and why. Based on a review of other European-alternatives
directories in December 2026. They list thousands of consumer and SaaS tools; this site stays deliberately
narrower: business IT and cybersecurity procurement, regulation (NIS2, DORA, CRA, Data Act, SEAL levels),
public-sector policy and sourced deep dives, with a source for every claim.

Status: **now** (in progress), **next**, **later**, **done**. Suggestions are welcome as GitHub issues.

## Priorities

In this order, biggest gain first:

1. **Respond quickly to contributions.** Handle open company submissions visibly: verify them against
   official registers, add or decline them with a reason, and close the issue. A fast response shows that
   the GitHub route works and brings in more submissions.
2. **Keep the database complete and current** (see *Database* below).
3. **One new deep dive**, starting with the AWS European Sovereign Cloud.

## Database

| Status | Item |
|---|---|
| done | **New category: OT, RTU and SCADA.** Industrial control systems, remote terminal units, SCADA and industrial networking for energy, water and other critical infrastructure, with a guide and the questions to ask suppliers. Builds on the existing OT Security category and the OT section of the cybersecurity page. |
| done | **New candidates:** Aiven, Meilisearch and Vespa added; Quickwit on the ownership changes to watch. CrateDB waits until its new Liechtenstein owner is verifiable. |
| done | **Updates:** guardsix's acquisition of Logmanager, Sekoia's registered office, self-hosted edition and sources, current SEC filings for Elastic. |
| done | **"Last checked" date shown on every company entry**, so readers see how fresh each entry is and old entries get checked again. |

## Trust and data quality

| Status | Item |
|---|---|
| next | **Three separate checks per company:** legal seat, control (ownership) and hosting, each Yes / Partly / Unknown with a dated source. Makes the classification explainable step by step. |
| next | **Source type per fact:** company register, annual report, regulator, or the vendor's own claim. |
| next | **Procurement fields per company:** certifications (ISO 27001, BSI C5, SecNumCloud, ENS), data processing agreement and standard contractual clauses available, public sub-processor list, data export and exit terms. |
| done | **Automatic weekly maintenance on the server:** check source links and company websites for dead links and ownership changes, and send an alert to the maintainer (systemd timer on the web server, every Monday). Includes time-bound checks, such as certification renewals mentioned in articles. |
| done | **Database log** of additions, removals, ownership changes and corrections on its own page (`changes.html`), also as JSON. |

## Deep dives

| Status | Item |
|---|---|
| next | **AWS European Sovereign Cloud:** what is actually European about it. |
| later | **Microsoft sovereign cloud and EU Data Boundary:** the promise compared with the US CLOUD Act. |
| later | **SAP:** a European company with large US dependencies. |
| later | **A positive counter-example,** such as Proton or Hetzner. |
| later | **Migration guides** for the most common switches. |
| done | Deep dives section with "How European is Elastic?", "How European is your hardware?" and the worked example on where an IT budget goes. |

## Tools for buyers

| Status | Item |
|---|---|
| later | **Tender text generator:** choose requirements (European ownership, exit plan, data location, SEAL level) and copy ready-made clauses with their legal sources. |
| later | **Stack check:** paste a list of suppliers, see dependencies and European options, export the result as a tender annex. Runs only in the browser. |
| later | **Alternatives per capability** in the guides (for example compute, object storage and databases instead of "AWS"), each with a "check before switching" note. |
| later | **Shareable comparison and shortlist export** for the existing compare feature. |
| later | **Cloud Sovereignty Framework mapping** per company: which SEAL criteria are evidenced and which are not checked. |

## Reach and reuse

| Status | Item |
|---|---|
| next | **Search engine consoles:** register the site with Bing Webmaster Tools (which feeds ChatGPT search, Copilot and DuckDuckGo) and Google Search Console. |
| later | **Listings and communities:** european-alternatives.eu, r/BuyFromEU, Mastodon and Dutch public-sector networks (PIANOo, VNG), and curated lists of European technology, following each one's rules (first candidate: the "Related Reading" section of awesome-eu-infra, contributions via Codeberg). |
| later | **Learn from usage:** review Search Console and Simple Analytics to see which pages attract visitors and where they leave. |
| later | **Newsletter** built from the RSS feed of "What's new" (hosted European service or self-hosted). |
| done | **Open data:** a stable, versioned JSON API (`api/v1/`, CC BY 4.0) and a "Listed on EU Tech Compass" badge for listed companies (`open-data.html`). |
| done | AI-search optimisation (Article markup, llms.txt questions, IndexNow script), maintainer wiki and segment-based translation workflow. |

## What we deliberately do not do

- Paid listings, sponsored placements or affiliate links. Inclusion stays free and editorial.
- An AI chat box on the site.
- Consumer apps outside business IT, unless relevant to organisations.
