# Environment needed by tools/

Python 3.11 (the machine this was developed on has 3.11.0 at
`C:\Users\HBoloid\AppData\Local\Programs\Python\Python311\python.exe`).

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
