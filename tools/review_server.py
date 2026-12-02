"""Local server for the review pages: serves the project and saves edits.

The pages used to write through the browser's File System Access API, which
means a permission dialog per file and a fresh one whenever Chrome forgets the
grant. A server that accepts the save instead removes all of that, and -- the
reason it exists -- lets one edit land in two places at once: the voice table
the line was edited in, and review/all.tsv, which is the source of truth the
game text is built from.

Writes are confined to review/*.tsv and voices_ru/*.wav, and the socket is
bound to the loopback address, so this is not a way into the machine. Audio
that is not already PCM WAV is converted on the way in with ffmpeg: the game's
wave bank takes nothing else, so an mp3 left lying in the folder would simply
be skipped by the bank builder without a word.

    python tools/review_server.py [--port 8765]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import texlib
import tsvfile

ROOT = Path(__file__).resolve().parent.parent
ALL = ROOT / 'review/all.tsv'
# Запасной заголовок: только на случай, если файла ещё нет. Писать всегда
# нужно заголовком самого файла -- иначе колонка, добавленная сбоку
# (так пропала ship), молча исчезает при первом же сохранении.
ALL_HEAD = ['file', 'key', 'en', 'ru', 'ru_ja', 'final', 'note']
SAVEABLE = re.compile(r'^review/[A-Za-z0-9_]+\.tsv$')
VOICES = ROOT / 'voices_ru'
# a cue name and nothing else -- the name decides where the audio lands in the
# game, and it is the only part of an upload that is allowed to touch the disk
VOICE_NAME = re.compile(r'^[A-Z]\d{2}-\d{2}[a-z]?-[A-Z]{2}\.wav$')
# Текстуры: ключ из review/textures.tsv -- <архив>/<путь внутри архива>.
TEX_ORIG = ROOT / 'textures/original'
TEX_RU = ROOT / 'textures/ru'
TEX_KEY = re.compile(r'^[A-Za-z0-9_]+(/[A-Za-z0-9_.\- ]+)+\.(dds|png)$')
MAX_UPLOAD = 32 << 20


def png_name(key):
    """PNG-текстуры остаются под своим именем, DDS получают суффикс .png."""
    return key if key.lower().endswith('.png') else key + '.png'


def tex_list():
    """Что уже в работе: ключ -> время правки, чтобы страница показала статус.

    Перед этим подбираем файлы, сохранённые Photoshop не в ту папку, -- тем
    же правилом, что и сборщик, иначе карточка не узнает о правке до установки.
    """
    out = {}
    if TEX_RU.exists():
        try:
            keys = {r['key'] for r in tsvfile.read(ROOT / 'review/textures.tsv')}
            texlib.adopt_strays(TEX_RU, keys)
        except Exception:
            pass
        for p in TEX_RU.rglob('*.png'):
            rel = p.relative_to(TEX_RU).as_posix()
            key = rel[:-4] if rel.lower().endswith('.dds.png') else rel
            out[key] = int(p.stat().st_mtime)
    return out


def photoshop():
    """Путь к Photoshop, если он есть; иначе откроем тем, что назначено на PNG."""
    if os.environ.get('GINGA_EDITOR'):
        return os.environ['GINGA_EDITOR']
    for base in (r'C:\Program Files\Adobe', r'C:\Program Files (x86)\Adobe'):
        for d in sorted(Path(base).glob('Adobe Photoshop*'), reverse=True):
            exe = d / 'Photoshop.exe'
            if exe.exists():
                return str(exe)
    return ''


def write_tsv(path, head, rows):
    tsvfile.write(path, head, rows)


# Чем строка опознаётся в каждой таблице. Первый набор, который целиком есть
# и в присланных данных, и в файле, и используется для сопоставления.
ID_COLS = (('file', 'key'), ('keys', 'cue'), ('cue',), ('key',), ('n',))


def merge_keeping_unknown(path, head, rows):
    """Дописать присланное поверх файла, не теряя колонок, которых страница не знает.

    Страница сохраняет таблицу целиком: если она была открыта до того, как в
    файле появилась новая колонка, она пришлёт строки без неё -- и колонка
    обнулится. Так уже пропал черновик с японского на 1258 строках. Поэтому
    всё, чего в присланных данных нет, берётся из файла.
    """
    if not path.exists():
        return head, rows, []
    old = tsvfile.read(path)
    if not old:
        return head, rows, []
    old_head = list(old[0])
    missing = [c for c in old_head if c not in head]
    if not missing:
        return head, rows, []

    ids = next((c for c in ID_COLS
                if all(k in old_head for k in c) and all(k in (rows[0] if rows else {}) for k in c)),
               None)
    if ids is None:
        # опознать строки нечем -- безопаснее отказать, чем стереть
        raise ValueError('в присланных данных нет колонок %s, и строки не сопоставить'
                         % ', '.join(missing))
    index = {tuple(r.get(k, '') for k in ids): r for r in old}
    for r in rows:
        prev = index.get(tuple(r.get(k, '') for k in ids))
        if prev:
            for c in missing:
                r[c] = prev.get(c, '')
    return old_head, rows, missing


def sync_all(edits):
    """Push per-key line edits into the final column of review/all.tsv."""
    if not edits or not ALL.exists():
        return 0, []
    rows = tsvfile.read(ALL)
    n, missing = 0, []
    by_key = {}
    for r in rows:
        by_key.setdefault(r['key'], r)
    for key, text in edits.items():
        r = by_key.get(key) or by_key.get('#' + key.lstrip('#'))
        if r is None:
            missing.append(key)
            continue
        if (r.get('final') or '') != text:
            r['final'] = text
            n += 1
    if n:
        write_tsv(ALL, list(rows[0]) if rows else ALL_HEAD, rows)
    return n, missing


def voice_list():
    return sorted(p.name for p in VOICES.glob('*.wav')) if VOICES.exists() else []


def looks_like_wav(b):
    return b[:4] == b'RIFF' and b[8:12] == b'WAVE'


def to_pcm_wav(data, name):
    """Привести что угодно к тому PCM, который принимает банк игры.

    В .xwb ложатся только несжатые данные, поэтому mp3 в папке озвучки был бы
    файлом, который сборщик молча пропустит. Преобразуем сразу при загрузке:
    моно 16 бит, частота как в исходнике -- ровно то, чем уже собраны
    работающие реплики.
    """
    exe = shutil.which('ffmpeg')
    if not exe:
        raise ValueError('нужен ffmpeg, чтобы принять не-WAV; в PATH его нет')
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / ('in_' + name)
        dst = Path(d) / 'out.wav'
        src.write_bytes(data)
        r = subprocess.run([exe, '-v', 'error', '-y', '-i', str(src),
                            '-ac', '1', '-c:a', 'pcm_s16le', str(dst)],
                           capture_output=True, text=True)
        if r.returncode or not dst.exists():
            raise ValueError('ffmpeg не смог прочитать файл: %s'
                             % (r.stderr or '').strip()[:200])
        return dst.read_bytes()


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] == '/api/tables':
            self.reply({'ok': True,
                        'voices': sorted(p.name for p in (ROOT / 'review').glob('voices_*.tsv')),
                        'files': voice_list(), 'textures': tex_list()})
            return
        SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self):
        path = self.path.split('?')[0]
        if path == '/api/voice':
            self.upload_voice()
            return
        if path == '/api/voice-delete':
            self.delete_voice()
            return
        if path == '/api/texture-edit':
            self.texture_edit()
            return
        if path == '/api/texture-reset':
            self.texture_reset()
            return
        if path != '/api/save':
            self.send_error(404)
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'] or 0)))
        except Exception as e:
            self.reply({'ok': False, 'error': 'не разобрал запрос: %s' % e})
            return

        name = body.get('table', '')
        if not SAVEABLE.match(name):
            self.reply({'ok': False, 'error': 'сюда писать нельзя: %s' % name})
            return

        try:
            rows = body.get('rows') or []
            head = body.get('head') or (list(rows[0]) if rows else [])
            kept = []
            if rows:
                head, rows, kept = merge_keeping_unknown(ROOT / name, head, rows)
                write_tsv(ROOT / name, head, rows)
            synced, missing = sync_all(body.get('edits') or {})
            self.reply({'ok': True, 'rows': len(rows), 'synced': synced,
                        'missing': missing, 'kept': kept})
        except Exception as e:
            self.reply({'ok': False, 'error': str(e)})

    def upload_voice(self):
        name = self.headers.get('X-Voice-Name', '')
        if not VOICE_NAME.match(name):
            self.reply({'ok': False, 'error': 'имя не похоже на реплику: %r' % name})
            return
        size = int(self.headers['Content-Length'] or 0)
        if size <= 0 or size > MAX_UPLOAD:
            self.reply({'ok': False, 'error': 'странный размер файла: %d' % size})
            return
        VOICES.mkdir(parents=True, exist_ok=True)
        body = self.rfile.read(size)
        converted = False
        if not looks_like_wav(body):
            try:
                body = to_pcm_wav(body, self.headers.get('X-Source-Name', 'audio'))
                converted = True
            except ValueError as e:
                self.reply({'ok': False, 'error': str(e)})
                return
        tmp = VOICES / (name + '.tmp')
        tmp.write_bytes(body)
        tmp.replace(VOICES / name)
        self.reply({'ok': True, 'name': name, 'size': len(body),
                    'converted': converted, 'files': voice_list()})

    def texture_key(self, with_base=False):
        try:
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'] or 0)))
        except Exception:
            body = {}
        key = body.get('key', '')
        base = body.get('base', '') or ''
        bad = next((k for k in (key, base) if k and (not TEX_KEY.match(k) or '..' in k)), None)
        if not key or bad is not None:
            self.reply({'ok': False, 'error': 'странный ключ текстуры: %r' % (bad or key)})
            return (None, None) if with_base else None
        return (key, base) if with_base else key

    def texture_edit(self):
        """Копия оригинала в textures/ru (если её ещё нет) и открыть в редакторе.
        Правка сохраняется в тот же файл -- это и есть то, что уйдёт в игру."""
        key, base = self.texture_key(with_base=True)
        if not key:
            return
        # За основу можно взять другой языковой вариант той же текстуры
        # (в немецкой надпись бывает короче или её нет вовсе); в игру файл
        # всё равно ляжет на место запрошенного ключа.
        src = TEX_ORIG / png_name(base or key)
        dst = TEX_RU / png_name(key)
        if not src.exists():
            self.reply({'ok': False, 'error': 'нет оригинала %s — запустите export_textures.py' % src.name})
            return
        fresh = not dst.exists()
        if fresh:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)   # без метаданных: время файла = начало правки
        exe = photoshop()
        try:
            if exe:
                subprocess.Popen([exe, str(dst)])
            else:
                os.startfile(str(dst))
        except OSError as e:
            self.reply({'ok': False, 'error': 'не открылось: %s' % e})
            return
        self.reply({'ok': True, 'key': key, 'fresh': fresh,
                    'editor': Path(exe).stem if exe else 'программа по умолчанию',
                    'textures': tex_list()})

    def texture_reset(self):
        """Убрать нашу версию -- в игре снова будет оригинал."""
        key = self.texture_key()
        if not key:
            return
        dst = TEX_RU / png_name(key)
        if dst.exists():
            dst.unlink()
        self.reply({'ok': True, 'key': key, 'textures': tex_list()})

    def delete_voice(self):
        name = self.headers.get('X-Voice-Name', '')
        if not VOICE_NAME.match(name):
            self.reply({'ok': False, 'error': 'имя не похоже на реплику: %r' % name})
            return
        p = VOICES / name
        if p.exists():
            p.unlink()
        self.reply({'ok': True, 'name': name, 'files': voice_list()})

    def reply(self, obj):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        # the tables change under the page all the time; a cached copy would
        # quietly show yesterday's text
        self.send_header('Cache-Control', 'no-store')
        SimpleHTTPRequestHandler.end_headers(self)

    def log_message(self, fmt, *args):
        if self.command == 'POST':
            SimpleHTTPRequestHandler.log_message(self, fmt, *args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    a = ap.parse_args()
    handler = partial(Handler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), handler)
    print('Открыто: http://localhost:%d/review/app.html' % a.port)
    print('Правки сохраняются кнопкой на странице. Ctrl+C — остановить.')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nостановлено')


if __name__ == '__main__':
    raise SystemExit(main())
