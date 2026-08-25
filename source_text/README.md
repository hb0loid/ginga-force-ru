# Original text corpus

This directory is a reproducible UTF-8 snapshot of the original Ginga Force
text resources. It is deliberately tracked in git so later Russian edits can
always be compared with the shipped English, Japanese, French, and German.

Regenerate it from the clean archive baselines:

```powershell
python tools\export_original_text.py
```

The exporter uses the pre-patch backups for `common.sfa`, `data.sfa`, and
`J4EndingMonologue.sfa`. It stops instead of silently reading a modified Steam
archive when one of those baselines is missing.

Canonical backup files:

- `common.sfa.bak-20260607-171740`
- `data.sfa.bak-repacker-20260825-191349`
- `J4EndingMonologue.sfa.bak-20260605-180130`

All other canonical `.sfa` files are the unmodified current Steam files named
in `archives.tsv`.

Files:

- `files/` contains every editable `.lua`, `.txt`, `.csv`, `.scx`, and `.ini`
  archive entry converted to UTF-8. The original byte hash and encoding remain
  recorded in `manifest.tsv`.
- `archives.tsv` identifies the exact source archive and SHA-256 used.
- `manifest.tsv` inventories every entry in every canonical archive, including
  binary assets and textual `.lws` scene descriptions that are not translation
  material.
- `ui_text.tsv` flattens the four `txt/<locale>.lua` UI tables.
- `scenario_text.tsv` flattens all four scenario tables. `text_json` preserves
  embedded newlines and punctuation without ambiguity.
- `words_text.tsv` flattens all four numbered `words_<locale>.txt` tables.
- `cinema_text.tsv` collects visible text commands from the opening, ending
  monologues, and credits scripts.

Do not edit this directory for the Russian translation. Put translations in a
separate tree and compare them against this snapshot.
