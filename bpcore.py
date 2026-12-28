# -*- coding: utf-8 -*-
"""上传任务编排：本机切图 -> 打包分片 -> 断点续传 -> 完成/失败返还"""
import json
import os
import re
import shutil
import tarfile
import time

import requests

import bpsecure
import bptiler
from bpapi import ApiError, SessionExpired

CHUNK_LIMIT = 64 * 1024 * 1024
META_FILE = 'meta.json'

# 与服务器 api/client.php 中 api_tar_check() 的白名单保持一致
_ALLOW = re.compile(
    r'^(panos/pano/(f|r|b|l|u|d)/l[0-9]{1,2}/[0-9]{1,5}/l[0-9]{1,2}_(f|r|b|l|u|d)_[0-9]{1,5}_[0-9]{1,5}\.jpg'
    r'|panos/pano/mobile/pano_(f|r|b|l|u|d)\.jpg'
    r'|(preview|thumb|pano|cover)\.jpg'
    r'|big\.dzi'
    r'|big_files/[0-9]{1,3}/[0-9]{1,5}_[0-9]{1,5}\.(jpg|png)'
    r'|meta\.json)$')


class NeedQuota(Exception):
    pass


class JobCancelled(Exception):
    pass


class JobFailed(Exception):
    pass


def _record_path(jid):
    return os.path.join(bpsecure.jobs_dir(), '%d.json' % int(jid))


def load_records():
    out = []
    d = bpsecure.jobs_dir()
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if not n.endswith('.json'):
            continue
        try:
            with open(os.path.join(d, n), 'r', encoding='utf-8') as f:
                r = json.load(f)
            if isinstance(r, dict) and r.get('id'):
                out.append(r)
        except Exception:
            continue
    out.sort(key=lambda x: x.get('created', 0), reverse=True)
    return out


def save_record(rec):
    p = _record_path(rec['id'])
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(rec, f, ensure_ascii=False)
    os.replace(tmp, p)


def drop_record(jid):
    try:
        p = _record_path(jid)
        if os.path.isfile(p):
            os.remove(p)
    except OSError:
        pass


def _out_dir(rec):
    return os.path.join(bpsecure.jobs_dir(), str(rec['id']), 'out')


def _rm_jobdir(jid):
    p = os.path.join(bpsecure.jobs_dir(), str(jid))
    if os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)


def collect_files(out_dir):
    files = []
    bad = []
    for base, dirs, fs in os.walk(out_dir):
        dirs.sort()
        for f in sorted(fs):
            #目录里即使残留中间的 src_pyramid.tif 也忽略，不作为瓦片上传
            if f in (META_FILE, bptiler.TMP_TIF_NAME) or f.startswith('.'):
                continue
            p = os.path.join(base, f)
            rel = os.path.relpath(p, out_dir).replace(os.sep, '/')
            if not _ALLOW.match(rel):
                bad.append(rel)
                continue
            try:
                files.append((rel, p, os.path.getsize(p)))
            except OSError:
                continue
    if bad:
        raise JobFailed('切片目录包含非法文件：' + ', '.join(bad[:3]))
    files.sort(key=lambda x: x[0])
    if not files:
        raise JobFailed('切片结果为空')
    return files


def plan_chunks(files, limit=CHUNK_LIMIT):
    chunks = []
    cur = []
    size = 0
    for rel, p, sz in files:
        if cur and size + sz > limit:
            chunks.append(cur)
            cur = []
            size = 0
        cur.append((rel, p))
        size += sz
    if cur:
        chunks.append(cur)
    return chunks


def _md5_file(path):
    import hashlib
    h = hashlib.md5()
    with open(path, 'rb') as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _make_tar(files, dest):
    with tarfile.open(dest, 'w') as tf:
        for rel, p in files:
            tf.add(p, arcname=rel, recursive=False)


def _upload_all(api, jid, out_dir, progress_cb, should_cancel):
    files = collect_files(out_dir)
    chunks = plan_chunks(files)
    total = len(chunks)

    done = set()
    try:
        st = api.jobState(jid)
        if int(st.get('status', 0)) == 1:
            return total, total
        done = set(int(x) for x in (st.get('chunks') or []))
    except SessionExpired:
        raise
    except ApiError:
        done = set()

    tar_path = os.path.join(bpsecure.jobs_dir(), '%d.upload.tar' % int(jid))
    try:
        for idx, group in enumerate(chunks):
            if should_cancel():
                raise bptiler.TileCancelled('已取消')
            if idx in done:
                progress_cb(60 + int(39.0 * (idx + 1) / total),
                            '分片 %d/%d 已上传，跳过' % (idx + 1, total))
                continue
            progress_cb(60 + int(39.0 * idx / total), '打包分片 %d/%d' % (idx + 1, total))
            _make_tar(group, tar_path)
            md5 = _md5_file(tar_path)
            last = None
            for attempt in range(3):
                if should_cancel():
                    raise bptiler.TileCancelled('已取消')
                try:
                    api.jobUpload(jid, idx, total, md5, tar_path)
                    last = None
                    break
                except ApiError as e:
                    last = e
                    if not e.retryable:
                        raise
                    time.sleep(2 + attempt * 3)
            if last is not None:
                raise last
            progress_cb(60 + int(39.0 * (idx + 1) / total), '分片 %d/%d 已上传' % (idx + 1, total))
    finally:
        try:
            if os.path.isfile(tar_path):
                os.remove(tar_path)
        except OSError:
            pass
    return total, total


def _finalize(api, jid, out_dir, progress_cb):
    meta_path = os.path.join(out_dir, META_FILE)
    with open(meta_path, 'r', encoding='utf-8') as f:
        meta = json.load(f)
    progress_cb(99, '服务器校验并创建作品…')
    d = api.jobFinalize(jid, meta)
    progress_cb(100, '作品创建完成')
    return d


def _refund(api, jid, reason):
    try:
        api.jobFail(jid, reason)
    except Exception:
        pass


def _check_quota(api):
    q = api.quota()
    quota = int(q.get('quota') or 0)
    if quota < 1:
        raise NeedQuota('剩余额度 %d 张，不足 1 张。请先在网页端购买额度后再上传。' % quota)
    return q


def start(api, src, name, ptype, progress_cb, should_cancel):
    """新任务：切图 + 上传"""
    w, h = bptiler.probe(src)
    if int(ptype) == 1 and not bptiler.is_panorama(w, h):
        raise JobFailed('全景图宽高比必须为 2:1（当前 %dx%d）' % (w, h))

    _check_quota(api)
    progress_cb(1, '创建作品任务…')
    created = api.jobCreate(name, ptype, w, h, os.path.getsize(src))
    jid = int(created['id'])

    rec = {
        'id': jid,
        'name': name,
        'ptype': int(ptype),
        'src': os.path.abspath(src),
        'width': w,
        'height': h,
        'state': 'running',
        'created': int(time.time()),
    }
    save_record(rec)
    out_dir = _out_dir(rec)
    os.makedirs(out_dir, exist_ok=True)

    pg = bptiler.Progress(
        lambda p, m: progress_cb(2 + int(57.0 * p / 100.0), m),
        should_cancel)

    try:
        bptiler.tile(src, out_dir, ptype, pg)
        _upload_all(api, jid, out_dir, progress_cb, should_cancel)
        d = _finalize(api, jid, out_dir, progress_cb)
        _cleanup_done(rec)
        return {'id': jid, 'url': api.base + '/bigpic.php?id=%d' % jid, 'quota': d.get('quota')}
    except bptiler.TileCancelled:
        _refund(api, jid, '用户取消上传，额度已返还')
        _rm_jobdir(jid)
        drop_record(jid)
        raise JobCancelled('已取消上传，额度已返还')
    except SessionExpired:
        rec['state'] = 'paused'
        save_record(rec)
        raise
    except (requests.RequestException, ApiError) as e:
        if isinstance(e, ApiError) and not e.retryable:
            _refund(api, jid, '上传失败：' + e.msg)
            _rm_jobdir(jid)
            drop_record(jid)
            raise JobFailed('上传失败：' + e.msg)
        rec['state'] = 'paused'
        save_record(rec)
        raise JobFailed('网络中断，任务已保留，可稍后继续上传')
    except Exception as e:
        _refund(api, jid, '切片失败：' + str(e)[:150])
        _rm_jobdir(jid)
        drop_record(jid)
        raise JobFailed('切片失败：%s' % e)


def resume(api, rec, progress_cb, should_cancel):
    """续传：从已切好的目录继续上传"""
    jid = int(rec['id'])
    out_dir = _out_dir(rec)
    if not os.path.isfile(os.path.join(out_dir, META_FILE)):
        raise JobFailed('本地切片数据不完整，无法续传，请重新选择图片上传')

    rec['state'] = 'running'
    save_record(rec)

    progress_cb(55, '恢复任务 #%d，检查已上传分片…' % jid)
    try:
        _upload_all(api, jid, out_dir, progress_cb, should_cancel)
        d = _finalize(api, jid, out_dir, progress_cb)
        _cleanup_done(rec)
        return {'id': jid, 'url': api.base + '/bigpic.php?id=%d' % jid, 'quota': d.get('quota')}
    except bptiler.TileCancelled:
        _refund(api, jid, '用户取消上传，额度已返还')
        _rm_jobdir(jid)
        drop_record(jid)
        raise JobCancelled('已取消上传，额度已返还')
    except SessionExpired:
        rec['state'] = 'paused'
        save_record(rec)
        raise
    except (requests.RequestException, ApiError) as e:
        if isinstance(e, ApiError) and not e.retryable:
            _refund(api, jid, '上传失败：' + e.msg)
            _rm_jobdir(jid)
            drop_record(jid)
            raise JobFailed('上传失败：' + e.msg)
        rec['state'] = 'paused'
        save_record(rec)
        raise JobFailed('网络中断，任务已保留，可稍后继续上传')


def _cleanup_done(rec):
    jid = rec['id']
    _rm_jobdir(jid)
    drop_record(jid)


def discard(api, rec, reason='用户放弃未完成的作品，额度已返还'):
    jid = int(rec['id'])
    _refund(api, jid, reason)
    _rm_jobdir(jid)
    drop_record(jid)
