"""Shared bits of the texture pipeline: names, stray files, DDS encoding."""
import io
import re
import shutil
import struct
from pathlib import Path

import numpy as np
from PIL import Image

LOC = re.compile(r'_(en-US|ja-JP|de-DE|fr-FR)(\.(dds|png))$')


def png_name(key):
    """PNG-текстуры остаются под своим именем, DDS получают суффикс .png."""
    return key if key.lower().endswith('.png') else key + '.png'


def key_of(rel):
    """Обратно: относительный путь PNG в textures/ru -> ключ манифеста."""
    rel = rel.replace('\\', '/')
    return rel[:-4] if rel.lower().endswith('.dds.png') else rel


def adopt_strays(ru_dir, keys):
    """Подобрать файлы, сохранённые не туда.

    Photoshop при слоях в документе превращает Ctrl+S в «сохранить копию» с
    выбором места, и файл оказывается в корне textures/ru или рядом. Если имя
    файла однозначно указывает на одну текстуру, кладём его на её место.
    Возвращает список (откуда, куда). PSD и прочие рабочие файлы не трогаем.
    """
    ru_dir = Path(ru_dir)
    if not ru_dir.exists():
        return []
    by_base = {}
    for k in keys:
        by_base.setdefault(Path(png_name(k)).name.lower(), []).append(k)
    moved = []
    for p in list(ru_dir.rglob('*.png')):
        rel = p.relative_to(ru_dir).as_posix()
        if key_of(rel) in keys:
            continue                       # уже на месте
        cands = by_base.get(p.name.lower(), [])
        if len(cands) != 1:
            continue                       # не знаем, чья это картинка
        dst = ru_dir / png_name(cands[0])
        if dst.exists() and dst.stat().st_mtime >= p.stat().st_mtime:
            continue                       # на месте лежит более свежая правка
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(dst))
        moved.append((rel, dst.relative_to(ru_dir).as_posix()))
    return moved


# ---------- DDS ----------

def dds_header(d):
    """(fourcc or '', bits, masks, w, h, mips)"""
    h = d[:128]
    height, width = struct.unpack_from('<II', h, 12)
    mips = struct.unpack_from('<I', h, 28)[0] or 1
    fourcc = h[84:88].strip(b'\0').decode('ascii', 'replace')
    bits, rm, gm, bm, am = struct.unpack_from('<5I', h, 88)
    return fourcc, bits, (rm, gm, bm, am), width, height, mips


def mip_dims(w, h, n):
    out = []
    for _ in range(n):
        out.append((w, h))
        w, h = max(1, w // 2), max(1, h // 2)
    return out


def encode_masked(im, bits, masks):
    """Несжатый DDS по маскам -- обратное к decode в export_textures."""
    px = np.asarray(im.convert('RGBA')).reshape(-1, 4).astype(np.uint32)
    out = np.zeros(px.shape[0], np.uint32)
    for i, mask in enumerate(masks):
        if not mask:
            continue
        shift = (mask & -mask).bit_length() - 1
        n = bin(mask).count('1')
        v = (px[:, i] * ((1 << n) - 1) + 127) // 255
        out |= (v << shift) & mask
    dt = {8: np.uint8, 16: np.uint16, 32: np.uint32}[bits]
    return out.astype(dt).tobytes()


def alpha_block(vals):
    """Альфа-блок BC3 по правилу заводского кодировщика игры.

    Игра рисует блоки с произвольными концами 8-уровневого режима с
    призраками, хотя по спецификации они верны. В заводских файлах правило
    жёсткое: 6-уровневый режим -- только когда в блоке есть 0 или 255, но не
    оба (концы = min/max обычных значений, 0 и 255 -- спецсимволы 6 и 7);
    во всех остальных блоках 8-уровневый с концами max/min. Плоский блок:
    a0 == a1, индексы 0.
    Повторяем это правило, и блоки совпадают с заводскими побайтно.
    """
    vals = [int(v) for v in vals]
    hi, lo = max(vals), min(vals)
    if hi == lo:
        return bytes([hi, lo, 0, 0, 0, 0, 0, 0])
    has0, has255 = lo == 0, hi == 255
    if has0 == has255:
        # либо оба края, либо ни одного: 8-уровневый, концы max/min
        a0, a1 = hi, lo
        pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
        idx = [min(range(8), key=lambda j: abs(pal[j] - v)) for v in vals]
    else:
        mid = [v for v in vals if 0 < v < 255]
        if not mid:                       # только 0 и 255 быть не может (hi!=lo и не оба) -- один из них
            mid = [hi if hi != 255 else lo]
        a0, a1 = min(mid), max(mid)
        if a0 == a1:
            a1 = a0 + 1 if a0 < 255 else a0   # иначе блок читается как плоский
            if a1 == 255:                      # a0=254: шаг вверх упёрся -- шагнуть вниз
                a0, a1 = a0 - 1, 254
        pal = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
        idx = []
        for v in vals:
            if v == 0: idx.append(6)
            elif v == 255: idx.append(7)
            else: idx.append(min(range(6), key=lambda j: abs(pal[j] - v)))
    bits = 0
    for i, v in enumerate(idx):
        bits |= v << (3 * i)
    return bytes([a0, a1]) + bits.to_bytes(6, 'little')


def encode_dxt(im, fourcc):
    im = im.convert('RGBA')
    b = io.BytesIO()
    im.save(b, format='DDS', pixel_format=fourcc)
    data = bytearray(b.getvalue()[128:])
    if fourcc != 'DXT5':
        return bytes(data)
    w, h = im.size
    a = np.asarray(im)[..., 3]
    bw, bh = (w + 3) // 4, (h + 3) // 4
    pad = np.pad(a, ((0, bh * 4 - h), (0, bw * 4 - w)), mode='edge')
    off = 0
    for by in range(bh):
        for bx in range(bw):
            data[off:off + 8] = alpha_block(pad[by*4:by*4+4, bx*4:bx*4+4].reshape(-1))
            off += 16
    return bytes(data)


def keep_factory_blocks(im, original, encoded, fourcc):
    """Там, где картинка не отличается от декодированного заводского уровня,
    оставить заводские байты блока. Игра рисует перекодированные Pillow'ом
    DXT5-блоки с призраками, хотя декодируются они одинаково; заводские --
    чисто. Так фон остаётся побайтно родным, а перекодируется только правка.
    Возвращает (данные уровня 0, число заменённых блоков, всего блоков)."""
    w, h = im.size
    bs = 8 if fourcc == 'DXT1' else 16
    bw, bh = (w + 3) // 4, (h + 3) // 4
    n0 = bw * bh * bs
    dec = Image.open(io.BytesIO(bytes(original[:128]) + bytes(original[128:128 + n0]))).convert('RGBA')
    a = np.asarray(im.convert('RGBA')).astype(int)
    b = np.asarray(dec).astype(int)
    diff = np.abs(a - b).max(axis=2)
    pad = np.pad(diff, ((0, bh * 4 - h), (0, bw * 4 - w)))
    changed = pad.reshape(bh, 4, bw, 4).max(axis=(1, 3)) > 2
    out = bytearray(original[128:128 + n0])
    enc = encoded
    for i in np.flatnonzero(changed.reshape(-1)):
        out[i * bs:(i + 1) * bs] = enc[i * bs:(i + 1) * bs]
    return bytes(out), int(changed.sum()), bw * bh


def build_dds(im, original):
    """Собрать DDS в формате оригинала: тот же заголовок, все уровни мипов
    пересчитаны из картинки. Размер картинки обязан совпадать с исходным."""
    fourcc, bits, masks, w, h, mips = dds_header(original)
    if im.size != (w, h):
        raise ValueError('размер %dx%d, а в игре %dx%d' % (im.width, im.height, w, h))
    if fourcc and fourcc not in ('DXT1', 'DXT5'):
        raise ValueError('формат %s не поддержан' % fourcc)
    data = bytearray()
    for mw, mh in mip_dims(w, h, mips):
        level = im if (mw, mh) == (w, h) else im.resize((mw, mh), Image.LANCZOS)
        enc = encode_dxt(level, fourcc) if fourcc else encode_masked(level, bits, masks)
        if fourcc and (mw, mh) == (w, h):
            enc, n, total = keep_factory_blocks(level, original, enc, fourcc)
            build_dds.last = (n, total)
            if n == 0:
                return bytes(original)          # ничего не менялось -- отдать оригинал целиком
        data += enc
    out = bytes(original[:128]) + bytes(data)
    if len(out) != len(original):
        raise ValueError('собранный DDS %d байт, оригинал %d — цепочка мипов не сошлась'
                         % (len(out), len(original)))
    return out
