"""Apply a translation TSV to an original localisation table.

Reads the immutable snapshot under source_text/, never modifies it, and writes
a translated copy elsewhere. Refuses to produce output if any check fails, so a
broken table can never reach a repack.

TSV columns: key, en_json, ru_json, note
  * `en_json` is the expected original value. If the snapshot no longer matches
    it the row is rejected -- that means the corpus moved under the translation.
  * `ru_json` is the translated text. Leading/trailing whitespace does not have
    to be reproduced: the original padding (e.g. the three spaces in front of
    menu captions) is re-applied automatically.
  * Rows with an empty `ru_json` are skipped, so a partially filled sheet is fine.

Checks: key exists, original unchanged, printf specifiers preserved.
A differing `~` count only warns -- it is a layout marker, not a format code.
"""
import argparse, csv, json, re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lua_table

# The space flag is deliberately not accepted: it makes ordinary prose look like
# a format string -- "over 65% of Seventia" reads as "% o", "nearing 70%
# completion" as "% c" -- and this corpus only ever uses %d, %s, %2d, %02d,
# %8s and %12.0f, none of which need it.
FMT = re.compile(r'%[-+#0]*\d*\.?\d*[diouxXeEfgGcsp]')

def pad_like(src, dst):
    lead = src[:len(src) - len(src.lstrip())]
    trail = src[len(src.rstrip()):]
    return lead + dst.strip() + trail

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, help='original .lua from source_text/')
    ap.add_argument('--tsv', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--strict-tilde', action='store_true')
    a = ap.parse_args()

    base = open(a.base, encoding='utf-8').read()
    orig = lua_table.parse(base)
    rows = list(csv.DictReader(open(a.tsv, encoding='utf-8'), delimiter='\t'))

    new, errors, warnings, skipped = {}, [], [], 0
    for i, r in enumerate(rows, 2):
        k = (r.get('key') or '').strip()
        if not k:
            continue
        ru_raw = r.get('ru_json') or ''
        if not ru_raw.strip():
            skipped += 1
            continue
        try:
            ru = json.loads(ru_raw)
            en = json.loads(r['en_json'])
        except Exception as e:
            errors.append('line %d [%s]: bad JSON: %s' % (i, k, e)); continue
        if k not in orig:
            errors.append('line %d [%s]: key not in %s' % (i, k, os.path.basename(a.base))); continue
        if orig[k] != en:
            errors.append('line %d [%s]: original changed\n     sheet=%r\n     file =%r'
                          % (i, k, en, orig[k])); continue
        val = pad_like(orig[k], ru)
        if sorted(FMT.findall(orig[k])) != sorted(FMT.findall(val)):
            errors.append('line %d [%s]: printf specifiers differ: %s vs %s'
                          % (i, k, FMT.findall(orig[k]), FMT.findall(val))); continue
        if orig[k].count('~') != val.count('~'):
            msg = 'line %d [%s]: "~" count %d -> %d' % (i, k, orig[k].count('~'), val.count('~'))
            (errors if a.strict_tilde else warnings).append(msg)
            if a.strict_tilde:
                continue
        new[k] = val

    for w in warnings:
        print('  warn: %s' % w)
    if errors:
        print('\nREFUSING TO WRITE -- %d error(s):' % len(errors))
        for e in errors:
            print('  %s' % e)
        return 1

    text, replaced, missing = lua_table.replace(base, new)
    if missing:
        print('REFUSING TO WRITE -- keys vanished during rewrite: %s' % sorted(missing))
        return 1
    check = lua_table.parse(text)
    for k, v in new.items():
        if check[k] != v:
            print('REFUSING TO WRITE -- round-trip mismatch on %s' % k)
            return 1
    if len(check) != len(orig):
        print('REFUSING TO WRITE -- key count changed %d -> %d' % (len(orig), len(check)))
        return 1

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    print('translated %d key(s), %d row(s) left blank, %d warning(s)'
          % (len(replaced), skipped, len(warnings)))
    print('total keys preserved: %d   -> %s' % (len(check), a.out))
    return 0

if __name__ == '__main__':
    sys.exit(main())
