# -*- coding: utf-8 -*-
"""本地安全存储：设备标识、登录凭据、任务记录路径

登录凭据保存策略:
  Windows -> DPAPI (CryptProtectData，绑定当前 Windows 用户)
  macOS   -> 钥匙串 Keychain
  其它    -> 0600 权限文件（仅用于开发调试）
密码本身永不落盘。
"""
import base64
import json
import os
import subprocess
import sys

APP_NAME = 'BigpicClient'
KEYCHAIN_SERVICE = 'cn.sportfilm.bigpic-client'


def data_dir():
    if os.name == 'nt':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':
        base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base = os.path.join(os.path.expanduser('~'), '.bigpic-client')
    p = os.path.join(base, APP_NAME)
    if not os.path.isdir(p):
        os.makedirs(p, exist_ok=True)
    return p


def _config_path():
    return os.path.join(data_dir(), 'config.json')


def load_config():
    try:
        with open(_config_path(), 'r', encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_config(cfg):
    tmp = _config_path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _config_path())


def device_id():
    """稳定的本机标识（首次生成后固定）"""
    cfg = load_config()
    d = str(cfg.get('device_id') or '')
    if len(d) >= 8:
        return d
    d = os.urandom(24).hex()
    cfg['device_id'] = d
    save_config(cfg)
    return d


# ---------------- Windows DPAPI ----------------

def _dpapi(data, decrypt):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    def make_blob(raw):
        buf = ctypes.create_string_buffer(raw, len(raw))
        return BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    in_blob, keep_in = make_blob(data)
    ent_blob, keep_ent = make_blob(b'BigpicClient/v1')
    out_blob = BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if decrypt:
        ok = crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, ctypes.byref(ent_blob),
                                        None, None, 0, ctypes.byref(out_blob))
    else:
        ok = crypt32.CryptProtectData(ctypes.byref(in_blob), None, ctypes.byref(ent_blob),
                                      None, None, 0, ctypes.byref(out_blob))
    if not ok:
        raise OSError('DPAPI 调用失败')
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


# ---------------- macOS Keychain ----------------

def _keychain_write(payload_b64):
    subprocess.run(['security', 'delete-generic-password', '-a', APP_NAME, '-s', KEYCHAIN_SERVICE],
                   capture_output=True)
    r = subprocess.run(['security', 'add-generic-password', '-a', APP_NAME, '-s', KEYCHAIN_SERVICE,
                        '-w', payload_b64, '-U'], capture_output=True)
    if r.returncode != 0:
        raise OSError('写入钥匙串失败')


def _keychain_read():
    r = subprocess.run(['security', 'find-generic-password', '-a', APP_NAME, '-s', KEYCHAIN_SERVICE,
                        '-w'], capture_output=True)
    if r.returncode != 0:
        return ''
    return r.stdout.decode('utf-8', 'ignore').strip()


def _keychain_delete():
    subprocess.run(['security', 'delete-generic-password', '-a', APP_NAME, '-s', KEYCHAIN_SERVICE],
                   capture_output=True)


# ---------------- session ----------------

def _session_path():
    return os.path.join(data_dir(), 'session.dat')


def save_session(session):
    raw = json.dumps(session, ensure_ascii=False).encode('utf-8')
    if os.name == 'nt':
        blob = _dpapi(raw, decrypt=False)
        with open(_session_path(), 'wb') as f:
            f.write(b'DPAPI1' + base64.b64encode(blob))
        return
    if sys.platform == 'darwin':
        _keychain_write(base64.b64encode(raw).decode('ascii'))
        return
    p = _session_path()
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(base64.b64encode(raw))


def load_session():
    try:
        if os.name == 'nt':
            p = _session_path()
            if not os.path.isfile(p):
                return {}
            with open(p, 'rb') as f:
                blob = f.read()
            if not blob.startswith(b'DPAPI1'):
                return {}
            raw = _dpapi(base64.b64decode(blob[6:]), decrypt=True)
            d = json.loads(raw.decode('utf-8'))
            return d if isinstance(d, dict) else {}
        if sys.platform == 'darwin':
            s = _keychain_read()
            if not s:
                return {}
            d = json.loads(base64.b64decode(s).decode('utf-8'))
            return d if isinstance(d, dict) else {}
        p = _session_path()
        if not os.path.isfile(p):
            return {}
        with open(p, 'rb') as f:
            d = json.loads(base64.b64decode(f.read()).decode('utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def clear_session():
    try:
        if sys.platform == 'darwin' and os.name != 'nt':
            _keychain_delete()
        elif os.path.isfile(_session_path()):
            os.remove(_session_path())
    except Exception:
        pass


def jobs_dir():
    p = os.path.join(data_dir(), 'jobs')
    if not os.path.isdir(p):
        os.makedirs(p, exist_ok=True)
    return p
