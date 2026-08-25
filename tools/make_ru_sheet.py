"""Generate a translation TSV skeleton from the frozen original snapshot."""
import argparse, csv, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lua_table

ap = argparse.ArgumentParser()
ap.add_argument('--base', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--prefix', action='append', default=[])
ap.add_argument('--key', action='append', default=[])
ap.add_argument('--merge', help='existing sheet whose ru_json values are carried over')
a = ap.parse_args()

orig = lua_table.parse(open(a.base, encoding='utf-8').read())
keep = {}
if a.merge and os.path.exists(a.merge):
    for r in csv.DictReader(open(a.merge, encoding='utf-8'), delimiter='\t'):
        if (r.get('ru_json') or '').strip():
            keep[r['key']] = (r['ru_json'], r.get('note', ''))

sel = [k for k in orig if any(k.startswith(p) for p in a.prefix) or k in a.key]
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
with open(a.out, 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f, delimiter='\t', lineterminator='\n')
    w.writerow(['key', 'en_json', 'ru_json', 'note'])
    for k in sel:
        ru, note = keep.get(k, ('', ''))
        w.writerow([k, json.dumps(orig[k], ensure_ascii=False), ru, note])
print('%d keys -> %s (%d carried over)' % (len(sel), a.out, sum(1 for k in sel if k in keep)))
