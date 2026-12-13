# Translation brief (segment workflow)

You translate a small set of new or changed English segments for EU Tech Compass
(eu-techcompass.eu), a site on European IT procurement and digital sovereignty for
IT buyers and public-sector staff. Target language: **{LANG}**.

## Input and output

- Read `{WORK}/todo-{LANG}.json`: an object `{segment id: English text}`.
- Write `{WORK}/done-{LANG}.json`: the same ids, each with its translation. UTF-8,
  valid JSON, no other keys. Do not edit any other file.
- Do not read whole pages. To check how the site already words a term, grep the
  existing `{LANG}/` pages or `i18n/{LANG}/ui.json` for it (a few searches at most).

## Rules

1. Keep every HTML tag, attribute and `href` exactly as in the English text, in the
   same order. Translate only visible text and the values of `alt`, `title`,
   `aria-label` and `placeholder`.
2. Keep every `[[source-id]]` citation unchanged and in the same place relative to
   its sentence. Keep `<!-- COUNT:x --><!-- /COUNT -->` markers as they are.
3. Official document titles stay in their original language. Where the English
   gives a translation or gloss, translate that gloss. For Dutch titles in a Dutch
   translation, drop a gloss that would only repeat the title.
4. Names of laws: use the official name in the target language where one exists
   (e.g. Data Act → Dataverordening / Datenverordnung / règlement sur les données).
5. Dates and numbers in the target language's style, matching how the existing pages
   write them (e.g. a table row date like "20 Nov 2026" → the format of neighbouring
   rows in `{LANG}/netherlands-public-sector.html`).
6. Use the quotation marks that the existing `{LANG}/` pages use.
7. Plain, precise, neutral register; address the reader as the existing pages do
   (e.g. "u" in Dutch, "Sie" in German, "vous" in French). Do not add, drop or soften
   facts, hedges ("not binding", "at least") or numbers.
8. Keep acronyms (SEAL, DORA, NIS2, BIO2, SCCs, EUCS) unchanged unless the site
   already uses a local form.

When done, reply with one line: the number of segments written and any segment you
were unsure about.
