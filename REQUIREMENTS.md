# Environment needed by tools/

Python 3.11, at
`C:\Users\HBoloid\AppData\Local\Programs\Python\Python311\python.exe`.

**A second Python 3.12 is installed, comes first in PATH, and has none of these
packages.** Plain `python` from cmd or PowerShell therefore resolves to the
empty one, and every archive tool dies with `No module named 'Crypto'`. Use
`py -3.11`, or point `GINGA_PYTHON` at the right executable. `run_review.cmd`
and `apply_text_to_game.ps1` pick the interpreter themselves, by testing
whether it can import the packages rather than trusting PATH.

## Python packages

| Package        | Used by                                    |
|----------------|--------------------------------------------|
| `pycryptodome` | `sfa2.py`, `sfa2_extract.py`, `sfa_crypt_probe.py` (AES-256-CTR) |
| `capstone`     | `func.py`, `build_xrefs.py`, `pe_xref.py`, `dump_xref.py` |
| `pefile`       | `pe_xref.py`                               |
| `numpy`        | `voice_pitch.py`                           |
| `Pillow`       | the older font tools                       |
| `zopfli`       | `sfa_utils.py` (only for exact-size gzip repacking) |

```
pip install pycryptodome capstone pefile numpy Pillow zopfli
```

## External

- `ffmpeg` on PATH — `extract_voices.py` decodes MS-ADPCM with it.
  (present here at `C:\ffmpeg\bin\ffmpeg.exe`)

## Not required

`tools/sfa2.py` and `tools/sfa2_extract.py` need only `pycryptodome`. Archive
extraction does **not** depend on the memory dump or the xref index; those are
only for further reverse engineering.
