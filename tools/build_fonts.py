"""Build every font in fonts/projects/ straight from the factory archive.

The editor saves a project as one JSON: the atlas as embedded PNG plus the
glyph boxes. Turning that into what the game loads has three steps -- take the
shipped .sff/.dds, enlarge the atlas if the project outgrew it, then write the
drawn glyphs into both -- and each was a separate manual command. Doing it in
one pass from the factory archive means the result depends on nothing but the
projects: no half-built folder from a previous session can leak into it.

Nothing is installed here; the archive is repacked by apply_fonts_to_game.ps1.

    python tools/build_fonts.py --out build/fonts_ready
"""
import argparse
import base64
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from grow_atlas import build_dds

# The factory archive, not the "clean" backup taken later: that one already
# carried an early probe, and rebuilding from it would quietly reintroduce it.
FACTORY = Path(r'C:\Program Files (x86)\Steam\steamapps\common\GingaForce'
               r'\common.sfa.bak-20260607-171740')


def child_env():
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    return env


def factory_fonts(cache):
    """Extract the shipped fonts once, and reuse them afterwards."""
    if cache.exists() and any(cache.glob('*.sff')):
        return cache
    cache.parent.mkdir(parents=True, exist_ok=True)
    out = cache.parent / (cache.name + '_raw')
    subprocess.run([sys.executable, str(TOOLS / 'sfa2_extract.py'),
                    str(FACTORY), str(out), '--filter', 'fonts'],
                   check=True, capture_output=True, env=child_env())
    (out / 'fonts').replace(cache)
    return cache


def atlas_size(project):
    d = project.get('atlas_data')
    if d and ',' in d:
        with Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1]))) as im:
            return im.size
    return tuple(project['atlas_size'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'build/fonts_ready'))
    ap.add_argument('--only', default=None, help='один шрифт, для проверки')
    a = ap.parse_args()

    if not FACTORY.exists():
        raise SystemExit('нет заводского архива: %s' % FACTORY)

    base = factory_fonts(ROOT / 'build/factory_fonts')
    final_out = Path(a.out)
    out = final_out
    if not a.only:
        out = final_out.with_name(final_out.name + '.tmp')
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    stage = ROOT / 'build/fonts_stage'
    stage.mkdir(parents=True, exist_ok=True)

    projects = sorted((ROOT / 'fonts/projects').glob('*.json'))
    if a.only:
        projects = [p for p in projects if p.stem == a.only]
        if not projects:
            raise SystemExit('нет проекта %s' % a.only)

    built, failed = [], []
    for proj in projects:
        p = json.loads(proj.read_text(encoding='utf-8'))
        font = p.get('font') or proj.stem
        sff = base / (font + '.sff')
        dds = base / (font + '@3x.dds')
        if not dds.exists():
            dds = base / (font + '.dds')
        if not sff.exists() or not dds.exists():
            failed.append('%s: в заводском архиве нет .sff/.dds' % font)
            continue

        want = atlas_size(p)
        with Image.open(dds) as im:
            have = im.size
        use = dds
        if want != have:
            if want[0] < have[0] or want[1] < have[1]:
                failed.append('%s: атлас %sx%s не растёт из %sx%s'
                              % (font, want[0], want[1], have[0], have[1]))
                continue
            # Grow rightwards and/or downwards. Existing pixels stay anchored at
            # (0, 0), so every glyph keeps the coordinates stored in the SFF.
            with Image.open(dds) as im:
                big = Image.new('RGBA', want, (0, 0, 0, 0))
                big.paste(im.convert('RGBA'), (0, 0))
            use = stage / dds.name
            use.write_bytes(build_dds(big, dds.read_bytes()))
            print('%-26s атлас %dx%d -> %dx%d' % (font, have[0], have[1], *want))

        # This credits face is the one known exception: the game ignores
        # records appended past its shipped 337-entry table. Repoint unused
        # Japanese records instead, while every other font keeps the additive
        # builder that preserves all original glyphs.
        builder = ('build_font_from_project.py'
                   if font == 'J4EndingCreditsBody' else 'build_font_append.py')
        r = subprocess.run([sys.executable, str(TOOLS / builder),
                            '--project', str(proj), '--sff', str(sff),
                            '--dds', str(use), '--out-dir', str(out)],
                           capture_output=True, text=True, encoding='utf-8',
                           env=child_env())
        tail = (r.stdout or '').strip().splitlines()
        if r.returncode:
            failed.append('%s: %s' % (font, (r.stderr or r.stdout or '').strip()[:120]))
            continue
        note = next((l for l in tail if l.startswith('records')), '')
        built.append(font)
        print('%-26s %s' % (font, note))
        # правки заводских знаков видно сразу: они меняют и английский текст,
        # так что молча протаскивать их мимо глаз не стоит
        for line in tail:
            if line.startswith(('пробел', 'правки метрик', 'НЕ ПРИМЕНЕНО')):
                print('%-26s %s' % ('', line))
            elif line.startswith('   ') and any(
                    t.startswith('правки метрик') for t in tail):
                print('%-26s %s' % ('', line))

    print()
    print('собрано шрифтов: %d' % len(built))
    if failed:
        print('НЕ СОБРАЛИСЬ:')
        for f in failed:
            print('  ' + f)
        if not a.only:
            shutil.rmtree(out, ignore_errors=True)
    elif not a.only:
        shutil.rmtree(final_out, ignore_errors=True)
        out.replace(final_out)
    print('в %s' % final_out)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
