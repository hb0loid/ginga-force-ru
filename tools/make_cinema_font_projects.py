"""Create editable Cyrillic projects for the native opening/ending fonts."""
import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from patch_font_cyrillic_full import draw_glyphs, plan_glyphs
from sff_dump import parse_sff

FONT = Path(r'C:\Windows\Fonts\RobotoCondensed-Regular.ttf')
NAMES = ('J4EndingMonologueBody_Latin', 'J4OpeningRole', 'J4OpeningBody')
CANVAS_SIZES = {
    'J4EndingMonologueBody_Latin': (1024, 2048),
    'J4OpeningRole': (1024, 2048),
    'J4OpeningBody': (1024, 2048),
}


def data_url(image):
    b = io.BytesIO()
    image.save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode('ascii')


for name in NAMES:
    table = json.loads((ROOT / 'fonts/atlases' / (name + '.json')).read_text(encoding='utf-8'))
    _, shipped = parse_sff(ROOT / 'build/factory_fonts' / (name + '.sff'))
    image = Image.open(ROOT / 'fonts/atlases' / (name + '.png')).convert('RGBA')
    planned, height = plan_glyphs(shipped, image.width, image.height)
    drawn = draw_glyphs(image, planned, 1, height, FONT)
    canvas_size = CANVAS_SIZES[name]
    if drawn.width > canvas_size[0] or drawn.height > canvas_size[1]:
        raise ValueError(f'{name}: content size {drawn.size} exceeds canvas {canvas_size}')
    canvas = Image.new('RGBA', canvas_size, (0, 0, 0, 0))
    canvas.paste(drawn, (0, 0))
    drawn = canvas

    latin = []
    for g in table['glyphs']:
        latin.append({'ch': g['ch'], 'code': g['code'], 'x': g['x'], 'y': g['y'],
                      'w': g['w'], 'h': g['h'], 'left': g['left'], 'top': g['top'],
                      'adv': g['advance'], 'isNew': False})
    cyr = []
    for item in planned:
        g = item.glyph
        cyr.append({'ch': item.char, 'code': ord(item.char), 'x': g.x, 'y': g.y,
                    'w': g.w, 'h': g.h, 'left': g.left, 'top': g.top,
                    'adv': g.advance, 'isNew': True})
    project = {'kind': 'glyph-mapper-project', 'version': 2, 'font': name,
               'atlas_png': name + '.png', 'atlas_size': list(drawn.size),
               'atlas_data': data_url(drawn), 'scale': 1,
               'baseline_units': table['baseline_units'], 'guide_y': None,
               'glyphs': latin + cyr}
    out = ROOT / 'fonts/projects' / (name + '.json')
    out.write_text(json.dumps(project, ensure_ascii=False, indent=1), encoding='utf-8')
    print('%s: %d letters, %s' % (name, len(cyr), drawn.size))
