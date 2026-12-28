# -*- coding: utf-8 -*-
"""百亿大像素客户端 API

安全设计:
  * 仅允许 HTTPS，禁用系统代理环境变量，避免凭据被中间人截获；
  * 登录后使用一次性下发的 token + secret，secret 只在本机保存（DPAPI/Keychain）；
  * 每个请求带时间戳、随机数与 HMAC-SHA256 签名，服务器侧校验并防重放；
  * 设备标识绑定，token 30 天有效，可随时退出吊销；
  * 密码仅在登录请求中出现一次，不做任何本地存储。
"""
import hashlib
import hmac
import json
import os
import platform
import secrets
import time

import requests

DEFAULT_BASE = 'https://vr.sportfilm.cn'
API_PATH = '/api/client.php'
CLIENT_VER = '1.0.0'
CLIENT_UA = 'BigpicClient/%s (%s %s)' % (CLIENT_VER, platform.system(), platform.release())


class ApiError(Exception):
    def __init__(self, msg, code='', status=0):
        Exception.__init__(self, msg)
        self.msg = msg
        self.code = code
        self.status = status

    @property
    def retryable(self):
        if self.status >= 500:
            return True
        return self.code in ('AUTH', 'AUTH_EXPIRED', 'TIMESTAMP', 'NONCE', 'REPLAY', 'DEVICE', 'HTTPS_REQUIRED')


class SessionExpired(ApiError):
    pass


class BPClient(object):
    def __init__(self, base_url=DEFAULT_BASE, device_id='', token='', secret='', uid=0, nickname=''):
        base = (base_url or DEFAULT_BASE).strip().rstrip('/')
        if not base.lower().startswith('https://'):
            raise ApiError('客户端必须使用 HTTPS 连接服务器')
        self.base = base
        self.device_id = device_id or os.urandom(16).hex()
        self.token = token
        self.secret = secret
        self.uid = int(uid)
        self.nickname = nickname
        self.time_offset = 0.0

        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({
            'User-Agent': CLIENT_UA,
            'Accept': 'application/json',
            'X-Client-Version': CLIENT_VER,
        })

    # ---------- 基础 ----------

    def _url(self):
        return self.base + API_PATH

    def _sign_headers(self, method, act, extra):
        ts = int(time.time() + self.time_offset)
        nonce = secrets.token_hex(16)
        base = '%s\n%s\n%s\n%d\n%s\n%s' % (
            method, API_PATH, act, ts, nonce, hashlib.sha256(extra).hexdigest())
        sig = hmac.new(self.secret.encode('utf-8'), base.encode('utf-8'), hashlib.sha256).hexdigest()
        return {
            'Authorization': 'Bearer ' + self.token,
            'X-Device-Id': self.device_id,
            'X-Timestamp': str(ts),
            'X-Nonce': nonce,
            'X-Signature': sig,
        }

    def _parse(self, r):
        try:
            data = r.json()
        except Exception:
            if r.status_code >= 500:
                raise ApiError('服务器繁忙，请稍后重试', 'SERVER', r.status_code)
            raise ApiError('服务器返回异常（HTTP %d）' % r.status_code, 'HTTP', r.status_code)
        if not isinstance(data, dict) or not data.get('ok'):
            msg = (data or {}).get('msg') or '请求失败'
            code = (data or {}).get('code') or ''
            if r.status_code == 401:
                raise SessionExpired(msg, code, 401)
            raise ApiError(msg, code, r.status_code)
        return data

    def _call(self, method, act, payload=None, params=None, timeout=60):
        method = method.upper()
        body = b''
        headers = {}
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            headers['Content-Type'] = 'application/json; charset=utf-8'
        if self.token and self.secret:
            headers.update(self._sign_headers(method, act, body))
        q = {'act': act}
        if params:
            q.update(params)
        try:
            r = self.session.request(method, self._url(), params=q, data=body if body else None,
                                     headers=headers, timeout=timeout)
        except requests.RequestException as e:
            raise ApiError('网络连接失败：%s' % e, 'NETWORK')
        return self._parse(r)

    # ---------- 接口 ----------

    def ping(self):
        try:
            r = self.session.get(self._url(), params={'act': 'ping'}, timeout=20)
            d = self._parse(r)
            if d.get('time'):
                self.time_offset = float(d['time']) - time.time()
            return d
        except requests.RequestException as e:
            raise ApiError('无法连接服务器：%s' % e, 'NETWORK')

    def login(self, account, password):
        self.ping()
        payload = {
            'account': account,
            'password': password,
            'device_id': self.device_id,
            'device_name': (platform.node() or platform.system())[:80],
        }
        d = self._call('POST', 'login', payload, timeout=30)
        self.token = d.get('token', '')
        self.secret = d.get('secret', '')
        self.uid = int(d.get('uid') or 0)
        self.nickname = d.get('nickname') or account
        return d

    def logout(self):
        try:
            self._call('POST', 'logout', {}, timeout=20)
        finally:
            self.token = ''
            self.secret = ''

    def quota(self):
        return self._call('GET', 'quota', timeout=30)

    def jobs(self):
        return self._call('GET', 'jobs', timeout=30).get('list', [])

    def works(self, page=1):
        return self._call('GET', 'works', params={'page': int(page)}, timeout=30).get('list', [])

    def jobCreate(self, name, ptype, width, height, file_size, tiles=0, tile_bytes=0):
        return self._call('POST', 'jobCreate', {
            'name': name,
            'ptype': int(ptype),
            'width': int(width),
            'height': int(height),
            'file_size': int(file_size),
            'tiles': int(tiles),
            'tile_bytes': int(tile_bytes),
            'client_ver': CLIENT_VER,
        }, timeout=60)

    def jobState(self, jid):
        return self._call('GET', 'jobState', params={'id': int(jid)}, timeout=30)

    def jobUpload(self, jid, index, total, md5, path, timeout=600):
        extra = ('%d|%d|%d|%s' % (int(jid), int(index), int(total), md5)).encode('utf-8')
        headers = self._sign_headers('POST', 'jobUpload', extra)
        data = {'id': str(int(jid)), 'index': str(int(index)), 'total': str(int(total)), 'md5': md5}
        try:
            with open(path, 'rb') as f:
                files = {'file': ('chunk.tar', f, 'application/octet-stream')}
                r = self.session.post(self._url(), params={'act': 'jobUpload'}, data=data,
                                      files=files, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            raise ApiError('网络连接中断：%s' % e, 'NETWORK')
        return self._parse(r)

    def jobFinalize(self, jid, meta):
        return self._call('POST', 'jobFinalize', {'id': int(jid), 'meta': meta}, timeout=120)

    def jobFail(self, jid, reason):
        return self._call('POST', 'jobFail', {'id': int(jid), 'reason': reason}, timeout=60)
