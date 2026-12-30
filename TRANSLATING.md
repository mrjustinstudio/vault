# Translating The Vault

The Vault comes in English, Spanish, French, German and Portuguese (Brazil). The four
translations were made by machine, so some wording will be off. Fixes and new languages are
very welcome, and you don't need to be a programmer to help.

Names of games, consoles, companies, series and people are never translated: they come from
the game lists, Wikidata and IGDB as they are.

## How it works

- English is written in the code, and each English sentence is its own key.
- Each language is one plain JSON file in `frontend/src/locales/`: the English on the left,
  your words on the right (`es.json`, `pt-BR.json`).
- What the server says back (an error, a check's result) is in a second, smaller file of the
  same name in `backend/thevault/locales/`. Sentences both files have, such as
  "No such console.", must read the same in both: the tests check that.
- Values in braces, like `{who}` or `{n}`, are filled in by The Vault. Keep them as they are;
  you can move them around the sentence.

```json
{
  "Show older": "Ver más antiguos",
  "{who} added the user {target}.": "{who} añadió al usuario {target}."
}
```

Name a new file after the language, with its country only when it differs by country:
`it.json`, `nl.json`, `pt-PT.json`. Someone whose browser asks for Mexican Spanish (`es-MX`)
gets `es-MX.json` if there is one, and `es.json` if not.

## Words that change with a number

Some keys hold two English forms joined by `|`, one for 1 and one for every other number.
Give your language's forms by name: `one`, `two`, `few`, `many` and `other`, as your language
uses them ([the list for each language](https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html)).
`other` is always needed.

```json
{
  "{n} game|{n} games": { "one": "{n} juego", "other": "{n} juegos" }
}
```

## Fix a word

1. Find the English in the language's file (search for it).
2. Change the words on the right.
3. Send a pull request, or open an issue with the old and new wording.

## Add a language

1. Make the file, from the `frontend` folder:

   ```sh
   node scripts/i18n-check.mjs --write it
   ```

   It gets every key, with empty values.

2. Fill in every value, add the language to `LANGUAGES` in `frontend/src/i18n.js` (with its
   name in its own language), and send a pull request. A maintainer can finish a half-done
   file for you.

## Keep files up to date

`node scripts/i18n-check.mjs` (in `frontend`) and `python scripts/i18n_check.py` (in `backend`)
list what each file is missing and what it has that the code no longer uses, and fail when a
word is missing. With `--write LANG` the file keeps every
translation that still matches, drops the old ones and adds the new keys empty.

The web tests check every file too: each must have every word the code uses, only words the
code uses, and a translation may only use the `{values}` its English has.

## For developers

- `t('Save')`, `t('Remove {name}?', { name })` and `tp(count, '{n} game', '{n} games')` from
  `frontend/src/i18n.js`. Words kept outside a component are marked `N('…')`, or kept in
  `labels({ … })`, and shown with `t()`.
- New text goes straight into all four files in the same change (APP-BASELINE.md, item 6):
  the tests fail until it does.
- Write one key per whole sentence, with `{values}` for anything that changes. Never glue
  translated pieces together. Keys must be plain strings in quotes, so the check finds them.
- On the server, `tr('No such game.')` and `tr_n(n, '{n} minute', '{n} minutes')` from
  `backend/thevault/words.py` answer in the language the page sent (`Accept-Language`, set by
  `frontend/src/api.js`). Words kept at module level are marked `keep('…')`. Log lines and
  what's stored in the database stay English; background work has no language.
- Events (System > Events) keep a code on the server, such as `user.add`; the sentence for
  each is in `frontend/src/events.js`.
