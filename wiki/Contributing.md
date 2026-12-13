# Contributing

Everything behind eu-techcompass.eu is in this repository: the page texts in seven languages, the company database (`data/companies.json`), the source list (`data/sources.json`) and the build scripts (`tools/`). Contributions are welcome.

## Report an error or propose a company

Open an issue in this repository with one of the templates. Reports go through GitHub only, so they stay public and traceable:

- **Correction**: something is wrong or outdated, such as an ownership change, a broken link or a wrong date.
- **New company**: a European company that is missing from the database.

Always include a link to an official source: a company imprint, annual report, register entry, law or regulator. Facts without a source cannot be published.

## Send a change

1. Fork the repository and make your change. The English pages in the repository root are authoritative; translations live in `de/`, `fr/`, `es/`, `it/`, `pl/` and `nl/`.
2. Cite every fact with a number, date or legal requirement as `[[source-id]]`, and add the source to `data/sources.json` if it is new.
3. Run `python tools/build.py` and fix any errors. Warnings about translations are fine: English is shown until a translation exists.
4. Open a pull request that explains what you changed and why.

You don't have to translate your change. The editor translates changes with the [segment workflow](Translating-changes.md). Improvements to an existing translation are very welcome.

## What gets accepted

Inclusion and classification follow the editorial principles and methodology in [methodology/](../methodology/). Companies cannot pay to be listed, listed higher or removed. Every change is reviewed by the editor before it goes online.
