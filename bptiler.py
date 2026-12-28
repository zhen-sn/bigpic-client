# -*- coding: utf-8 -*-
"""
百亿大像素客户端 - 本机切图引擎

支持两种模式:
  1) 全景 (2:1 等距柱状) -> krpano 立方体多级瓦片
     panos/pano/<face>/l<k>/<row>/l<k>_<face>_<row>_<col>.jpg
     panos/pano/mobile/pano_<face>.jpg
     preview.jpg / thumb.jpg / meta.json
  2) 平面 (任意比例) -> OpenSeadragon 兼容 DZI
     big.dzi / big_files/<level>/<col>_<row>.jpg
     preview.jpg / thumb.jpg / meta.json

要点:
  * 源图先转为分块金字塔 TIFF，之后所有读取都是低内存随机访问；
  * 全景逐级选取不小于 4*face 的源图层，逐 512 瓦片做经纬映射；
  * 平面按 DZI 规范逐级缩放切片，256 瓦片、overlap=1；
  * 磁盘只写瓦片，不保留中间大图。
"""
import json
import math
import os
import time

import numpy as np
import pyvips

TILE = 512
FACES = ['f', 'r', 'b', 'l', 'u', 'd']
DZI_TILE = 256
DZI_OVERLAP = 1

IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp', '.bmp')

TMP_TIF_NAME = 'src_pyramid.tif'


def _tmp_tif_path(out):
    """中间金字塔 TIFF 放在切片输出目录之外，避免残留文件被当成切片结果"""
    return os.path.join(os.path.dirname(os.path.normpath(os.path.abspath(out))), TMP_TIF_NAME)


def _drop_tmp(tif_path, tmp_tif):
    """删除中间金字塔 TIFF（Windows 上可能被 vips 缓存占用，失败也不影响切图结果）"""
    if tif_path != tmp_tif:
        return
    try:
        pyvips.cache_drop_all()
    except Exception:
        pass
    try:
        if os.path.isfile(tmp_tif):
            os.remove(tmp_tif)
    except OSError:
        pass


class TileError(Exception):
    pass


class TileCancelled(Exception):
    pass


class Progress(object):
    """进度回调 + 取消检查"""

    def __init__(self, cb=None, should_cancel=None):
        self.cb = cb or (lambda pct, msg='': None)
        self.should_cancel = should_cancel or (lambda: False)
        self._last = -1
        self._ts = 0.0

    def __call__(self, pct, msg=''):
        if self.should_cancel():
            raise TileCancelled('已取消')
        pct = max(0, min(100, int(pct)))
        now = time.time()
        if pct != self._last or now - self._ts >= 1.0:
            self._last = pct
            self._ts = now
            try:
                self.cb(pct, msg)
            except Exception:
                pass


def probe(path):
    """读取源图尺寸，不完整解码"""
    if not os.path.isfile(path):
        raise TileError('源文件不存在')
    ext = os.path.splitext(path)[1].lower()
    if ext not in IMAGE_EXT:
        raise TileError('不支持的图片格式：' + ext)
    im = pyvips.Image.new_from_file(path)
    w, h = int(im.width), int(im.height)
    if w <= 0 or h <= 0:
        raise TileError('无法识别图片尺寸')
    return w, h


def prepare_pyramid(src, tmp_tif, pg):
    """源图转分块金字塔 TIFF（流式，低内存）"""
    pg(2, '读取源图…')
    im = pyvips.Image.new_from_file(src, access='sequential')
    if im.width <= 0 or im.height <= 0:
        raise TileError('无法识别源图尺寸')
    if im.hasalpha():
        im = im.flatten(background=[255, 255, 255])
    if im.bands == 1:
        im = im.colourspace('srgb')
    elif im.interpretation == 'cmyk':
        im = im.colourspace('srgb')
    if im.format == 'ushort':
        im = (im.cast('float') / 257.0).cast('uchar')
    elif im.format != 'uchar':
        im = im.cast('uchar')

    pg(3, '建立金字塔中间层（超大图耗时较长，请耐心等待）…')
    im.tiffsave(tmp_tif, tile=True, tile_width=TILE, tile_height=TILE,
                pyramid=True, bigtiff=True, compression='jpeg', Q=90)
    return int(im.width), int(im.height)


def is_pyramid_tiff(path):
    if os.path.splitext(path)[1].lower() not in ('.tif', '.tiff'):
        return False
    try:
        a = pyvips.Image.tiffload(path, page=1)
        return a.width > 0
    except Exception:
        return False


def pick_page(tif_path, face_size, max_page):
    """选取宽度 >= 4*face_size 的最大金字塔层，避免上采样"""
    need = face_size * 4
    best = 0
    best_w = 0
    for p in range(max_page + 1):
        try:
            w = pyvips.Image.tiffload(tif_path, page=p, access='random').width
        except Exception:
            break
        if w >= need:
            best, best_w = p, w
        else:
            break
    if best_w == 0:
        best_w = pyvips.Image.tiffload(tif_path, page=0).width
    return best, best_w


def face_maps(face, s, x0, y0, w, h, Wk, Hk):
    """计算某块(face 内 x0,y0,w,h)对应的源图坐标(u,v)，float32"""
    xs = (2.0 * (np.arange(x0, x0 + w, dtype=np.float32) + 0.5) / s - 1.0)
    ys = (1.0 - 2.0 * (np.arange(y0, y0 + h, dtype=np.float32) + 0.5) / s)
    X = np.broadcast_to(xs[None, :], (h, w))
    Y = np.broadcast_to(ys[:, None], (h, w))
    one = np.float32(1.0)
    if face == 'f':
        dx, dy, dz = X, Y, one
    elif face == 'b':
        dx, dy, dz = -X, Y, -one
    elif face == 'r':
        dx, dy, dz = one, Y, -X
    elif face == 'l':
        dx, dy, dz = -one, Y, X
    elif face == 'u':
        dx, dy, dz = X, one, -Y
    else:  # d
        dx, dy, dz = X, -one, Y
    dx = np.ascontiguousarray(dx, dtype=np.float32)
    dy = np.ascontiguousarray(dy, dtype=np.float32)
    dz = np.ascontiguousarray(dz, dtype=np.float32)
    n = np.sqrt(dx * dx + dy * dy + dz * dz)
    lon = np.arctan2(dx, dz)
    lat = np.arcsin(dy / n)
    u = (lon / np.float32(2.0 * math.pi) + 0.5) * Wk
    v = (np.float32(0.5) - lat / np.float32(math.pi)) * Hk
    u = u + Wk  # 复制图右半部分，规避 0/360 接缝
    np.clip(u, Wk, 2 * Wk - 1, out=u)
    np.clip(v, 0, Hk - 1, out=v)
    return np.ascontiguousarray(u, dtype=np.float32), np.ascontiguousarray(v, dtype=np.float32)


def save_tile(img, path, quality):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    img.jpegsave(path, Q=quality, optimize_coding=True, strip=True, subsample_mode='on')


def _walk_stats(root):
    files = 0
    total = 0
    for base, _dirs, fs in os.walk(root):
        for f in fs:
            files += 1
            try:
                total += os.path.getsize(os.path.join(base, f))
            except OSError:
                pass
    return files, total


def _write_previews(src_path, tif_path, out, pg, pct_from=90):
    pg(pct_from, '生成预览图…')
    try:
        prev = pyvips.Image.thumbnail(tif_path, 2048, linear=True)
    except Exception:
        prev = pyvips.Image.thumbnail(src_path, 2048, linear=True)
    prev.jpegsave(os.path.join(out, 'preview.jpg'), Q=80, strip=True)

    pg(pct_from + 3, '生成缩略图…')
    try:
        thumb = pyvips.Image.thumbnail(tif_path, 600, linear=True)
    except Exception:
        thumb = pyvips.Image.thumbnail(src_path, 600, linear=True)
    thumb.jpegsave(os.path.join(out, 'thumb.jpg'), Q=82, strip=True)


def tile_panorama(src, out, pg, quality=85):
    """2:1 全景 -> 立方体多级瓦片"""
    if not os.path.isdir(out):
        os.makedirs(out, exist_ok=True)
    t0 = time.time()
    W, H = probe(src)
    if W < 1024 or H < 512:
        raise TileError('全景图分辨率过小（至少 1024x512）')

    tmp_tif = _tmp_tif_path(out)
    if is_pyramid_tiff(src):
        tif_path = src
        pg(8, '源图为金字塔 TIFF，直接使用')
    else:
        W, H = prepare_pyramid(src, tmp_tif, pg)
        tif_path = tmp_tif

    base = min(W // 4, H // 2)
    if base < 64:
        raise TileError('无法计算立方体面尺寸')
    S = base

    levels = []
    s = TILE
    while s < S:
        levels.append(s)
        s *= 2
    levels.append(S)

    total_tiles = 0
    for s in levels:
        n = (s + TILE - 1) // TILE
        total_tiles += n * n * 6

    max_page = 0
    while True:
        try:
            pyvips.Image.tiffload(tif_path, page=max_page + 1).width
            max_page += 1
        except Exception:
            break

    pg(8, '开始切片：%d 层，约 %d 个瓦片' % (len(levels), total_tiles))

    done = 0
    panos_root = os.path.join(out, 'panos', 'pano')
    interp = None
    for level_no, face_size in enumerate(levels, start=1):
        page, _pw = pick_page(tif_path, face_size, max_page)
        src_img = pyvips.Image.tiffload(tif_path, page=page, access='random')
        Wk, Hk = int(src_img.width), int(src_img.height)
        src2 = src_img.replicate(2, 1)
        if interp is None:
            interp = pyvips.Interpolate.new('bicubic')

        n = (face_size + TILE - 1) // TILE
        for face in FACES:
            for yi in range(n):
                y0 = yi * TILE
                h = min(TILE, face_size - y0)
                for xi in range(n):
                    x0 = xi * TILE
                    w = min(TILE, face_size - x0)
                    u, v = face_maps(face, face_size, x0, y0, w, h, Wk, Hk)
                    mu = pyvips.Image.new_from_memory(u.tobytes(), w, h, 1, 'float')
                    mv = pyvips.Image.new_from_memory(v.tobytes(), w, h, 1, 'float')
                    tile = src2.mapim(mu.bandjoin(mv), interpolate=interp)
                    path = os.path.join(
                        panos_root, face, 'l%d' % level_no, str(yi + 1),
                        'l%d_%s_%d_%d.jpg' % (level_no, face, yi + 1, xi + 1))
                    save_tile(tile, path, quality)
                    done += 1
                    if done % 30 == 0 or done == total_tiles:
                        pg(8 + 80.0 * done / max(1, total_tiles),
                           '切片 l%d  %d/%d' % (level_no, done, total_tiles))
        pg(8 + 80.0 * done / max(1, total_tiles), 'l%d 完成' % level_no)
        del src_img, src2

    pg(90, '生成移动端瓦片…')
    mobile_size = min(1024, S)
    mpage, mpw = pick_page(tif_path, mobile_size, max_page)
    msrc = pyvips.Image.tiffload(tif_path, page=mpage, access='random')
    mh = int(msrc.height)
    msrc2 = msrc.replicate(2, 1)
    mdir = os.path.join(panos_root, 'mobile')
    os.makedirs(mdir, exist_ok=True)
    for face in FACES:
        u, v = face_maps(face, mobile_size, 0, 0, mobile_size, mobile_size, int(mpw), mh)
        mu = pyvips.Image.new_from_memory(u.tobytes(), mobile_size, mobile_size, 1, 'float')
        mv = pyvips.Image.new_from_memory(v.tobytes(), mobile_size, mobile_size, 1, 'float')
        img = msrc2.mapim(mu.bandjoin(mv), interpolate=pyvips.Interpolate.new('bicubic'))
        save_tile(img, os.path.join(mdir, 'pano_%s.jpg' % face), 82)

    _write_previews(src, tif_path, out, pg, 92)

    files, bytes_total = _walk_stats(panos_root)
    meta = {
        'version': 1,
        'mode': 'pano',
        'width': W,
        'height': H,
        'pixels': W * H,
        'maxface': S,
        'tilesize': TILE,
        'levels': [{'no': i + 1, 'size': x} for i, x in enumerate(levels)],
        'mobile_size': mobile_size,
        'tiles': files,
        'tile_bytes': bytes_total,
        'elapsed': int(time.time() - t0),
        'quality': quality,
        'name': 'pano',
    }
    with open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False)

    if tif_path == tmp_tif and os.path.isfile(tmp_tif):
        _drop_tmp(tif_path, tmp_tif)

    pg(100, '切片完成：%d 个文件，%.1f MB' % (files, bytes_total / 1048576.0))
    return meta


def _dzi_level_size(W, H, level, nlevels):
    k = nlevels - 1 - level
    return max(1, int(math.ceil(W / float(1 << k)))), max(1, int(math.ceil(H / float(1 << k))))


def tile_flat(src, out, pg, quality=85):
    """平面大像素 -> DZI (OpenSeadragon)"""
    if not os.path.isdir(out):
        os.makedirs(out, exist_ok=True)
    t0 = time.time()
    W, H = probe(src)
    if W < 256 or H < 256:
        raise TileError('图片分辨率过小（至少 256x256）')

    tmp_tif = _tmp_tif_path(out)
    if is_pyramid_tiff(src):
        tif_path = src
        pg(8, '源图为金字塔 TIFF，直接使用')
    else:
        W, H = prepare_pyramid(src, tmp_tif, pg)
        tif_path = tmp_tif

    nlevels = int(math.ceil(math.log(max(W, H), 2))) + 1
    total_tiles = 0
    for lv in range(nlevels):
        lw, lh = _dzi_level_size(W, H, lv, nlevels)
        total_tiles += ((lw + DZI_TILE - 1) // DZI_TILE) * ((lh + DZI_TILE - 1) // DZI_TILE)

    pg(8, '开始切片：%d 层，约 %d 个瓦片' % (nlevels, total_tiles))

    tiles_dir = os.path.join(out, 'big_files')
    done = 0
    for lv in range(nlevels - 1, -1, -1):
        lw, lh = _dzi_level_size(W, H, lv, nlevels)
        if (lw, lh) == (W, H):
            img = pyvips.Image.tiffload(tif_path, page=0, access='random')
        else:
            img = pyvips.Image.thumbnail(tif_path, lw, height=lh, size='force', linear=True)
        cols = (lw + DZI_TILE - 1) // DZI_TILE
        rows = (lh + DZI_TILE - 1) // DZI_TILE
        for row in range(rows):
            for col in range(cols):
                x0 = max(0, col * DZI_TILE - DZI_OVERLAP)
                y0 = max(0, row * DZI_TILE - DZI_OVERLAP)
                x1 = min(lw, col * DZI_TILE + DZI_TILE + DZI_OVERLAP)
                y1 = min(lh, row * DZI_TILE + DZI_TILE + DZI_OVERLAP)
                tile = img.crop(x0, y0, x1 - x0, y1 - y0)
                path = os.path.join(tiles_dir, str(lv), '%d_%d.jpg' % (col, row))
                save_tile(tile, path, quality)
                done += 1
                if done % 40 == 0 or done == total_tiles:
                    pg(8 + 80.0 * done / max(1, total_tiles),
                       '切片 L%d  %d/%d' % (lv, done, total_tiles))
        del img
        pg(8 + 80.0 * done / max(1, total_tiles), 'L%d 完成' % lv)

    with open(os.path.join(out, 'big.dzi'), 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<Image xmlns="http://schemas.microsoft.com/deepzoom/2008"\n'
                '  Format="jpg"\n  Overlap="%d"\n  TileSize="%d"\n  >\n'
                '  <Size\n    Height="%d"\n    Width="%d"\n  />\n</Image>\n'
                % (DZI_OVERLAP, DZI_TILE, H, W))

    _write_previews(src, tif_path, out, pg, 92)

    files, bytes_total = _walk_stats(tiles_dir)
    meta = {
        'version': 1,
        'mode': 'flat',
        'width': W,
        'height': H,
        'pixels': W * H,
        'maxface': 0,
        'tilesize': DZI_TILE,
        'levels': [],
        'mobile_size': 0,
        'tiles': files,
        'tile_bytes': bytes_total,
        'elapsed': int(time.time() - t0),
        'quality': quality,
        'name': 'flat',
    }
    with open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False)

    if tif_path == tmp_tif and os.path.isfile(tmp_tif):
        _drop_tmp(tif_path, tmp_tif)

    pg(100, '切片完成：%d 个文件，%.1f MB' % (files, bytes_total / 1048576.0))
    return meta


def is_panorama(width, height):
    """2:1 附近视为全景"""
    if height <= 0:
        return False
    return abs(width / float(height) - 2.0) <= 0.01


def tile(src, out, ptype, pg=None, quality=85):
    pg = pg or Progress()
    if int(ptype) == 1:
        return tile_panorama(src, out, pg, quality)
    return tile_flat(src, out, pg, quality)
