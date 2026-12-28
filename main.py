# -*- coding: utf-8 -*-
"""百亿大像素上传客户端

唯一功能：选择百亿级大像素图片 -> 本机切图 -> 上传服务器 -> 生成作品。
"""
import os
import sys
import time
import traceback

from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QStackedWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QProgressBar, QPlainTextEdit, QFileDialog,
    QMessageBox, QFrame, QCheckBox, QSizePolicy, QDialog, QScrollArea,
)

import bpsecure
import bpcore
import bpapi
import bptiler

WEB_BASE = 'https://vr.sportfilm.cn'
BUY_URL = WEB_BASE + '/add/bigpic'
PRICE = 100

APP_NAME = '百亿大像素客户端'
APP_VERSION = '1.0'


def resource_path(name):
    """兼容源码运行与 PyInstaller 打包后的资源路径。"""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def app_icon():
    return QIcon(resource_path('app_icon.ico'))

QSS = """
* { font-size: 13px; color: #e6e8ec; }
QWidget { background: #1b1b1d; }
QLabel { background: transparent; }
QCheckBox { background: transparent; }
QMainWindow, QWidget#root { background: #1b1b1d; }
QWidget#topbar { background: #1b1b1d; border-bottom: 1px solid #29292c; }
QWidget#surface { background: #1b1b1d; }
QFrame#card { background: #232326; border: 1px solid #2c2c30; border-radius: 12px; }
QFrame#statusbar { background: #232326; border: 0; border-radius: 10px; }
QFrame#rowitem { background: #232326; border: 0; border-radius: 12px; }
QFrame#rowitem:hover { background: #2a2a2e; }
QLabel#brand { font-size: 17px; font-weight: 700; color: #ffffff; letter-spacing: 1px; }
QLabel#h1 { font-size: 20px; font-weight: 600; color: #ffffff; }
QLabel#h2 { font-size: 15px; font-weight: 600; color: #ffffff; }
QLabel#dim { color: #8b8b92; }
QLabel#warn { color: #f5a623; }
QLabel#err { color: #ff6b6b; }
QLabel#ok { color: #4cd07d; }
QLabel#title { font-size: 14px; font-weight: 600; color: #f2f3f5; }
QLabel#meta { font-size: 12px; color: #8b8b92; }
QLineEdit { background: #2a2a2e; border: 1px solid #333338; border-radius: 8px; padding: 9px 12px; color: #f2f3f5; }
QLineEdit:focus { border-color: #2f7bf6; background: #26262a; }
QLineEdit::placeholder { color: #6f6f77; }
QPushButton { background: #2d2d32; border: 0; border-radius: 8px; padding: 9px 18px; color: #d8dade; }
QPushButton:hover { background: #3a3a40; }
QPushButton:pressed { background: #26262a; }
QPushButton:disabled { color: #6b6b73; background: #262629; }
QPushButton#primary { background: #2f7bf6; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background: #4388f8; }
QPushButton#primary:disabled { background: #2a3a55; color: #7d8ea6; }
QPushButton#accent { background: #f5a623; color: #ffffff; font-weight: 600; }
QPushButton#accent:hover { background: #ffb43c; }
QPushButton#accent:disabled { background: #4a3a21; color: #a08a66; }
QPushButton#ghost { background: transparent; border: 1px solid #3a3a40; color: #d8dade; }
QPushButton#ghost:hover { background: #2a2a2e; }
QPushButton#link { background: transparent; border: 0; color: #8b8b92; padding: 4px 8px; }
QPushButton#link:hover { color: #ffffff; }
QPushButton#danger { background: transparent; border: 0; color: #8b8b92; padding: 4px 8px; }
QPushButton#danger:hover { color: #ff6b6b; }
QPushButton#seg { background: #2a2a2e; border: 0; border-radius: 14px; padding: 6px 16px; color: #a9abb2; }
QPushButton#seg:hover { background: #34343a; }
QPushButton#seg:checked { background: #2f7bf6; color: #ffffff; font-weight: 600; }
QLabel#badgeBlue { background: #23334d; color: #6aa5ff; border-radius: 9px; padding: 3px 10px; font-size: 12px; }
QLabel#badgeOrange { background: #3d3020; color: #f5a623; border-radius: 9px; padding: 3px 10px; font-size: 12px; }
QLabel#badgeGray { background: #2c2c30; color: #8b8b92; border-radius: 9px; padding: 3px 10px; font-size: 12px; }
QLabel#badgeGreen { background: #1f3527; color: #4cd07d; border-radius: 9px; padding: 3px 10px; font-size: 12px; }
QProgressBar { border: 0; border-radius: 2px; background: #34343a; height: 4px; text-align: center; }
QProgressBar::chunk { border-radius: 2px; background: #2f7bf6; }
QPlainTextEdit { background: #202023; border: 1px solid #2c2c30; border-radius: 8px; color: #8b8b92; font-size: 12px; }
QTableWidget { background: #202023; border: 1px solid #2c2c30; border-radius: 8px; gridline-color: #2a2a2e; }
QHeaderView::section { background: #232326; border: 0; padding: 7px; color: #8b8b92; }
QTableWidget::item:selected { background: #23334d; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #3a3a40; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #4a4a52; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QCheckBox { color: #b8bac0; }
QMessageBox { background: #232326; }
"""


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return '-'
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return ('%.0f %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1024.0
    return '-'


def open_url(url):
    QDesktopServices.openUrl(QUrl(url))


# --------------------------------------------------------------------------
# 后台任务线程
# --------------------------------------------------------------------------

class UploadWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(dict)
    failed = Signal(str, str)  # 消息, 类型: cancel/quota/auth/error

    def __init__(self, api, mode, rec=None, src='', name='', ptype=1):
        QThread.__init__(self)
        self.api = api
        self.mode = mode
        self.rec = rec
        self.src = src
        self.name = name
        self.ptype = ptype
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _prog(self, pct, msg=''):
        self.progress.emit(int(pct), msg)

    def _cancelled(self):
        return self._cancel

    def run(self):
        try:
            if self.mode == 'new':
                res = bpcore.start(self.api, self.src, self.name, self.ptype,
                                   self._prog, self._cancelled)
            else:
                res = bpcore.resume(self.api, self.rec, self._prog, self._cancelled)
            self.finished_ok.emit(res)
        except bpcore.JobCancelled as e:
            self.failed.emit(str(e), 'cancel')
        except bpcore.NeedQuota as e:
            self.failed.emit(str(e), 'quota')
        except bpapi.SessionExpired as e:
            self.failed.emit(str(e), 'auth')
        except Exception as e:
            if os.environ.get('BIGPIC_DEBUG'):
                traceback.print_exc()
            self.failed.emit(str(e) or e.__class__.__name__, 'error')


# --------------------------------------------------------------------------
# 已上传作品线程（列表 + 缩略图缓存）
# --------------------------------------------------------------------------

class WorksWorker(QThread):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, api):
        QThread.__init__(self)
        self.api = api

    def run(self):
        try:
            items = self.api.works()
        except bpapi.SessionExpired as e:
            self.failed.emit('auth|' + str(e))
            return
        except Exception as e:
            self.failed.emit(str(e) or e.__class__.__name__)
            return

        try:
            cache = os.path.join(bpsecure.data_dir(), 'thumbs')
            os.makedirs(cache, exist_ok=True)
        except Exception:
            cache = ''

        for it in items:
            it['thumb_file'] = ''
            jid = int(it.get('id') or 0)
            rel = it.get('thumb') or ''
            if not cache or jid <= 0 or not rel:
                continue
            p = os.path.join(cache, '%d.jpg' % jid)
            if os.path.isfile(p):
                it['thumb_file'] = p
                continue
            try:
                r = self.api.session.get(self.api.base + rel, timeout=25)
                if r.status_code == 200 and r.content:
                    with open(p, 'wb') as f:
                        f.write(r.content)
                    it['thumb_file'] = p
            except Exception:
                pass
        self.done.emit(items)


# --------------------------------------------------------------------------
# 登录页
# --------------------------------------------------------------------------

class LoginPage(QWidget):
    logged_in = Signal(dict)

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.cfg = bpsecure.load_config()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(46, 40, 46, 36)
        lay.setSpacing(12)

        t = QLabel(APP_NAME)
        t.setObjectName('h1')
        lay.addWidget(t)
        sub = QLabel('本地切图上传· Windows / macOS' % APP_VERSION)
        sub.setObjectName('meta')
        lay.addWidget(sub)
        lay.addSpacing(18)

        lay.addWidget(QLabel('账号（手机号 / 邮箱）'))
        self.acc = QLineEdit(self.cfg.get('account', ''))
        self.acc.setPlaceholderText('请输入网站账号')
        lay.addWidget(self.acc)

        lay.addWidget(QLabel('密码'))
        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd.setPlaceholderText('请输入网站密码')
        lay.addWidget(self.pwd)

        self.remember = QCheckBox('记住账号（不保存密码）')
        self.remember.setChecked(bool(self.cfg.get('account')))
        lay.addWidget(self.remember)

        lay.addSpacing(6)
        self.btn = QPushButton('登 录')
        self.btn.setObjectName('primary')
        self.btn.setMinimumHeight(38)
        self.btn.clicked.connect(self.do_login)
        lay.addWidget(self.btn)

        self.tip = QLabel('')
        self.tip.setWordWrap(True)
        self.tip.setObjectName('err')
        lay.addWidget(self.tip)

        lay.addStretch(1)
        link = QLabel('<a href="%s" style="color:#4da3ff;text-decoration:none">'
                      '还没有额度？前往网页购买额度</a>' % BUY_URL)
        link.setOpenExternalLinks(True)
        lay.addWidget(link)

        self.pwd.returnPressed.connect(self.do_login)
        self.acc.returnPressed.connect(lambda: self.pwd.setFocus())

    def do_login(self):
        account = self.acc.text().strip()
        password = self.pwd.text()
        if not account or not password:
            self.tip.setText('请输入账号和密码')
            return
        self.tip.setText('')
        self.btn.setEnabled(False)
        self.btn.setText('登录中…')
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            api = bpapi.BPClient(bpsecure.load_config().get('server') or bpapi.DEFAULT_BASE,
                                 device_id=bpsecure.device_id())
            d = api.login(account, password)
            cfg = bpsecure.load_config()
            cfg['server'] = api.base
            cfg['account'] = account if self.remember.isChecked() else ''
            bpsecure.save_config(cfg)
            bpsecure.save_session({
                'base': api.base,
                'token': api.token,
                'secret': api.secret,
                'uid': api.uid,
                'nickname': api.nickname,
                'device_id': api.device_id,
            })
            self.pwd.clear()
            self.logged_in.emit({
                'api': api,
                'quota': d.get('quota', 0),
                'amount': d.get('amount', '0.00'),
            })
        except bpapi.ApiError as e:
            self.tip.setText(e.msg)
        except Exception as e:
            self.tip.setText('登录失败：%s' % e)
        finally:
            QApplication.restoreOverrideCursor()
            self.btn.setEnabled(True)
            self.btn.setText('登 录')


# --------------------------------------------------------------------------
# 上传弹窗（只需填写作品名称 + 选择图片）
# --------------------------------------------------------------------------

class UploadDialog(QDialog):
    def __init__(self, parent=None, mode='pano'):
        QDialog.__init__(self, parent)
        self.setWindowTitle('上传大像素全景' if mode == 'pano' else '上传大像素矩阵')
        self.setMinimumWidth(480)
        self.setModal(True)
        self.mode = mode
        self.path = ''
        self.width = 0
        self.height = 0
        self.ptype = 1 if mode == 'pano' else 2

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t = QLabel(self.windowTitle())
        t.setObjectName('h1')
        lay.addWidget(t)
        hint = QLabel('填写作品名称，选择 2:1 全景图片即可开始上传。'
                      if mode == 'pano' else
                      '填写作品名称，选择图片即可开始上传。')
        hint.setObjectName('meta')
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addSpacing(6)

        lay.addWidget(QLabel('作品名称'))
        self.name_ed = QLineEdit()
        self.name_ed.setMaxLength(100)
        self.name_ed.setPlaceholderText('给作品起个名字')
        lay.addWidget(self.name_ed)

        lay.addWidget(QLabel('作品图片'))
        row = QHBoxLayout()
        self.pick_btn = QPushButton('选择图片')
        self.pick_btn.setObjectName('ghost')
        self.pick_btn.clicked.connect(self._pick)
        row.addWidget(self.pick_btn)
        self.file_lb = QLabel('未选择图片')
        self.file_lb.setObjectName('meta')
        self.file_lb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addWidget(self.file_lb, 1)
        lay.addLayout(row)

        self.type_lb = QLabel('类型：2:1 全景大像素（立方体瓦片）'
                              if self.mode == 'pano' else
                              '类型：平面大像素（矩阵瓦片）')
        self.type_lb.setObjectName('meta')
        lay.addWidget(self.type_lb)
        lay.addSpacing(8)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('ghost')
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        self.ok_btn = QPushButton('开始上传')
        self.ok_btn.setObjectName('primary')
        self.ok_btn.setMinimumWidth(120)
        self.ok_btn.clicked.connect(self._accept)
        btns.addWidget(self.ok_btn)
        lay.addLayout(btns)

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(
            self, '选择大像素图片', bpsecure.load_config().get('last_dir', ''),
            '图片文件 (*.jpg *.jpeg *.png *.tif *.tiff *.webp)')
        if not path:
            return
        try:
            w, h = bptiler.probe(path)
        except Exception as e:
            QMessageBox.warning(self, '无法读取图片', str(e))
            return
        if w > 2000000 or h > 2000000:
            QMessageBox.warning(self, '图片过大', '单边尺寸不能超过 2000000 像素')
            return
        if self.mode == 'pano' and not bptiler.is_panorama(w, h):
            QMessageBox.warning(
                self, '不是全景图',
                '全景图宽高比必须为 2:1（当前 %d × %d）。\n\n'
                '如需上传该图片，请使用「上传大像素矩阵」。' % (w, h))
            return
        self.path = path
        self.width, self.height = w, h
        self.ptype = 1 if self.mode == 'pano' else 2
        mp = w * h / 1000000.0
        self.file_lb.setText('%s  ·  %d × %d  ·  %.1f MP（%s）' % (
            os.path.basename(path), w, h, mp, human_size(os.path.getsize(path))))
        self.type_lb.setText('类型：%s' % (
            '2:1 全景大像素（立方体瓦片）' if self.ptype == 1 else '平面大像素（矩阵瓦片）'))
        if not self.name_ed.text().strip():
            self.name_ed.setText(os.path.splitext(os.path.basename(path))[0][:100])
        cfg = bpsecure.load_config()
        cfg['last_dir'] = os.path.dirname(path)
        bpsecure.save_config(cfg)

    def _accept(self):
        if not self.path:
            QMessageBox.information(self, '请选择图片', '请选择需要上传的大像素图片')
            return
        if not self.name_ed.text().strip():
            QMessageBox.information(self, '请填写名称', '请填写作品名称')
            return
        self.accept()

    def value(self):
        return {
            'path': self.path,
            'width': self.width,
            'height': self.height,
            'ptype': self.ptype,
            'name': self.name_ed.text().strip(),
        }


# --------------------------------------------------------------------------
# 主界面
# --------------------------------------------------------------------------

class MainPage(QWidget):
    logged_out = Signal()

    def __init__(self, api, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName('root')
        self.api = api
        self.worker = None
        self.works_worker = None
        self.last_url = ''
        self._recs = []
        self._works = []
        self.mode = 'tasks'

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 顶部品牌栏
        top = QWidget()
        top.setObjectName('topbar')
        top.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(26, 12, 26, 12)
        tl.setSpacing(12)
        brand = QLabel('百亿大像素')
        brand.setObjectName('brand')
        tl.addWidget(brand)
        sub = QLabel('客户端 v%s' % APP_VERSION)
        sub.setObjectName('meta')
        tl.addWidget(sub)
        tl.addStretch(1)
        site = QPushButton('访问网页')
        site.setObjectName('ghost')
        site.clicked.connect(lambda: open_url(WEB_BASE))
        tl.addWidget(site)
        self.pano_btn = QPushButton('上传大像素全景')
        self.pano_btn.setObjectName('primary')
        self.pano_btn.setMinimumWidth(150)
        self.pano_btn.clicked.connect(lambda: self.open_upload('pano'))
        tl.addWidget(self.pano_btn)
        self.flat_btn = QPushButton('上传大像素矩阵')
        self.flat_btn.setObjectName('accent')
        self.flat_btn.setMinimumWidth(150)
        self.flat_btn.clicked.connect(lambda: self.open_upload('flat'))
        tl.addWidget(self.flat_btn)
        root.addWidget(top)

        body = QVBoxLayout()
        body.setContentsMargins(26, 16, 26, 20)
        body.setSpacing(14)
        root.addLayout(body, 1)

        # 状态条
        st = QFrame()
        st.setObjectName('statusbar')
        sl = QHBoxLayout(st)
        sl.setContentsMargins(20, 12, 14, 12)
        sl.setSpacing(12)
        self.quota_lb = QLabel('可用上传张数：-')
        self.quota_lb.setObjectName('title')
        sl.addWidget(self.quota_lb)
        self.bal_lb = QLabel('账户余额：-')
        self.bal_lb.setObjectName('meta')
        sl.addWidget(self.bal_lb)
        sl.addStretch(1)
        helpb = QPushButton('上传帮助')
        helpb.setObjectName('link')
        helpb.clicked.connect(lambda: open_url(BUY_URL))
        sl.addWidget(helpb)
        refresh = QPushButton('刷新')
        refresh.setObjectName('link')
        refresh.clicked.connect(self.refresh_quota)
        sl.addWidget(refresh)
        logout = QPushButton('退出登录')
        logout.setObjectName('link')
        logout.clicked.connect(self.do_logout)
        sl.addWidget(logout)
        body.addWidget(st)

        # 当前任务
        self.task_card = QFrame()
        self.task_card.setObjectName('card')
        tc = QVBoxLayout(self.task_card)
        tc.setContentsMargins(18, 14, 18, 14)
        tc.setSpacing(8)
        tr = QHBoxLayout()
        tr.setSpacing(10)
        self.task_title = QLabel('')
        self.task_title.setObjectName('title')
        tr.addWidget(self.task_title, 1)
        self.task_badge = QLabel('正在切片 0%')
        self.task_badge.setObjectName('badgeOrange')
        tr.addWidget(self.task_badge)
        self.cancel_btn = QPushButton('取消')
        self.cancel_btn.setObjectName('danger')
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_upload)
        tr.addWidget(self.cancel_btn)
        tc.addLayout(tr)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        tc.addWidget(self.bar)
        self.status_lb = QLabel('就绪')
        self.status_lb.setObjectName('meta')
        tc.addWidget(self.status_lb)
        self.task_card.setVisible(False)
        body.addWidget(self.task_card)

        # 作品列表切换
        rec_head = QHBoxLayout()
        rec_head.setSpacing(8)
        self.tab_tasks = QPushButton('未完成任务')
        self.tab_tasks.setObjectName('seg')
        self.tab_tasks.setCheckable(True)
        self.tab_tasks.setChecked(True)
        self.tab_tasks.clicked.connect(lambda: self.switch_view('tasks'))
        rec_head.addWidget(self.tab_tasks)
        self.tab_works = QPushButton('已上传作品')
        self.tab_works.setObjectName('seg')
        self.tab_works.setCheckable(True)
        self.tab_works.clicked.connect(lambda: self.switch_view('works'))
        rec_head.addWidget(self.tab_works)
        self.count_lb = QLabel('')
        self.count_lb.setObjectName('meta')
        rec_head.addWidget(self.count_lb)
        rec_head.addStretch(1)
        self.refresh_btn = QPushButton('刷新列表')
        self.refresh_btn.setObjectName('link')
        self.refresh_btn.clicked.connect(lambda: self.refresh_view())
        rec_head.addWidget(self.refresh_btn)
        self.log_btn = QPushButton('运行日志')
        self.log_btn.setObjectName('link')
        self.log_btn.setCheckable(True)
        self.log_btn.toggled.connect(self._toggle_log)
        rec_head.addWidget(self.log_btn)
        body.addLayout(rec_head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName('surface')
        holder.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.rows_lay = QVBoxLayout(holder)
        self.rows_lay.setContentsMargins(0, 0, 0, 0)
        self.rows_lay.setSpacing(10)
        self.rows_lay.addStretch(1)
        self.scroll.setWidget(holder)
        body.addWidget(self.scroll, 1)

        # 日志
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        self.log.setFixedHeight(96)
        self.log.setVisible(False)
        body.addWidget(self.log)

        self.refresh_records()
        if not self._recs:
            self.mode = 'works'
            self.tab_tasks.setChecked(False)
            self.tab_works.setChecked(True)
            self.load_works(True)

    # ---------- 基础 ----------

    def write_log(self, msg):
        self.log.appendPlainText(msg)

    def set_busy(self, busy):
        self.pano_btn.setEnabled(not busy)
        self.flat_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.scroll.setEnabled(not busy)
        if busy:
            self.task_card.setVisible(True)

    def _toggle_log(self, on):
        self.log.setVisible(bool(on))

    @staticmethod
    def _badge(lb, text, kind):
        lb.setText(text)
        lb.setObjectName(kind)
        lb.style().unpolish(lb)
        lb.style().polish(lb)

    @staticmethod
    def _time_text(ts):
        try:
            return time.strftime('%Y-%m-%d %H:%M', time.localtime(int(ts)))
        except Exception:
            return '-'

    def refresh_quota(self):
        try:
            d = self.api.quota()
            self.quota_lb.setText('可用上传张数：%d 张' % int(d.get('quota') or 0))
            self.bal_lb.setText('账户余额：¥%s' % (d.get('amount') or '0.00'))
        except bpapi.SessionExpired:
            self.do_logout()
        except bpapi.ApiError as e:
            self.quota_lb.setText('额度获取失败')
            self.write_log('额度获取失败：' + e.msg)
        except Exception as e:
            self.write_log('额度获取失败：%s' % e)

    def _clear_rows(self):
        while self.rows_lay.count():
            it = self.rows_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            del it

    def switch_view(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.tab_tasks.setChecked(mode == 'tasks')
        self.tab_works.setChecked(mode == 'works')
        self.refresh_view()

    def refresh_view(self):
        if self.mode == 'tasks':
            self.refresh_records()
        else:
            self.load_works(False)

    def refresh_records(self):
        self._clear_rows()
        self._recs = bpcore.load_records()
        self.count_lb.setText(('（%d 个）' % len(self._recs)) if self._recs else '')
        if not self._recs:
            empty = QLabel('暂无未完成的作品任务，点击右上角按钮开始上传。')
            empty.setObjectName('meta')
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(160)
            self.rows_lay.addWidget(empty)
        else:
            for rec in self._recs:
                self.rows_lay.addWidget(self._make_row(rec))
        self.rows_lay.addStretch(1)

    # ---------- 已上传作品 ----------

    def load_works(self, show_loading=True):
        if self.works_worker is not None:
            return
        if show_loading:
            self._clear_rows()
            self.count_lb.setText('')
            tip = QLabel('正在加载已上传作品…')
            tip.setObjectName('meta')
            tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tip.setMinimumHeight(160)
            self.rows_lay.addWidget(tip)
            self.rows_lay.addStretch(1)
        w = WorksWorker(self.api)
        w.done.connect(self.on_works)
        w.failed.connect(self.on_works_fail)
        w.finished.connect(self.on_works_end)
        self.works_worker = w
        w.start()

    def on_works(self, items):
        self._works = items or []
        self._clear_rows()
        self.count_lb.setText(('（%d 个）' % len(self._works)) if self._works else '')
        if not self._works:
            empty = QLabel('还没有已上传的作品，上传完成后会显示在这里。')
            empty.setObjectName('meta')
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(160)
            self.rows_lay.addWidget(empty)
        else:
            for it in self._works:
                self.rows_lay.addWidget(self._make_work_row(it))
        self.rows_lay.addStretch(1)

    def on_works_fail(self, msg):
        if msg.startswith('auth|'):
            QMessageBox.warning(self, '登录已失效', '登录状态已失效，请重新登录。')
            self.do_logout()
            return
        self._clear_rows()
        err = QLabel('作品加载失败：%s' % msg)
        err.setObjectName('meta')
        err.setAlignment(Qt.AlignmentFlag.AlignCenter)
        err.setMinimumHeight(160)
        self.rows_lay.addWidget(err)
        self.rows_lay.addStretch(1)

    def on_works_end(self):
        self.works_worker = None

    @staticmethod
    def _dt_text(s):
        s = str(s or '')
        return s[5:16] if len(s) >= 16 else s

    def _make_work_row(self, it):
        row = QFrame()
        row.setObjectName('rowitem')
        rl = QHBoxLayout(row)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(14)

        thumb = QLabel()
        thumb.setFixedSize(64, 64)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setObjectName('thumb')
        thumb.setStyleSheet(
            'QLabel#thumb { background: #2c2c30; border-radius: 10px; color: #8b8b92; font-size: 12px; }')
        pm = None
        tf = it.get('thumb_file') or ''
        if tf and os.path.isfile(tf):
            pm = QPixmap(tf)
        if pm is not None and not pm.isNull():
            thumb.setPixmap(pm.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        else:
            thumb.setText('全景' if int(it.get('ptype') or 1) == 1 else '矩阵')
        rl.addWidget(thumb)

        info = QVBoxLayout()
        info.setSpacing(5)
        name = QLabel(str(it.get('name') or '未命名作品'))
        name.setObjectName('title')
        info.addWidget(name)
        meta = QLabel('%d × %d  ·  %s  ·  %s' % (
            int(it.get('width') or 0), int(it.get('height') or 0),
            human_size(it.get('size') or 0), self._dt_text(it.get('time'))))
        meta.setObjectName('meta')
        info.addWidget(meta)
        badge = QLabel('已完成')
        badge.setObjectName('badgeGreen')
        badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        info.addWidget(badge)
        rl.addLayout(info, 1)

        ob = QPushButton('打开作品')
        ob.setObjectName('ghost')
        url = self.api.base + (it.get('url') or '/bigpic.php?id=%d' % int(it.get('id') or 0))
        ob.clicked.connect(lambda _=False, u=url: open_url(u))
        rl.addWidget(ob)
        return row

    def _thumb_pixmap(self, rec):
        p = os.path.join(bpsecure.jobs_dir(), str(rec.get('id')), 'out', 'preview.jpg')
        if not os.path.isfile(p):
            return None
        pm = QPixmap(p)
        if pm.isNull():
            return None
        return pm.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)

    def _make_row(self, rec):
        row = QFrame()
        row.setObjectName('rowitem')
        rl = QHBoxLayout(row)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(14)

        thumb = QLabel()
        thumb.setFixedSize(64, 64)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setObjectName('thumb')
        thumb.setStyleSheet(
            'QLabel#thumb { background: #2c2c30; border-radius: 10px; color: #8b8b92; font-size: 12px; }')
        pm = self._thumb_pixmap(rec)
        if pm is not None:
            thumb.setPixmap(pm)
        else:
            thumb.setText('全景' if int(rec.get('ptype') or 1) == 1 else '矩阵')
        rl.addWidget(thumb)

        info = QVBoxLayout()
        info.setSpacing(5)
        name = QLabel(str(rec.get('name') or '未命名作品'))
        name.setObjectName('title')
        info.addWidget(name)
        meta = QLabel('%d × %d  ·  %s' % (
            int(rec.get('width') or 0), int(rec.get('height') or 0),
            self._time_text(rec.get('created'))))
        meta.setObjectName('meta')
        info.addWidget(meta)
        if rec.get('state') == 'paused':
            badge = QLabel('上传中断，可继续')
            badge.setObjectName('badgeOrange')
        else:
            badge = QLabel('准备中')
            badge.setObjectName('badgeGray')
        badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        info.addWidget(badge)
        rl.addLayout(info, 1)

        if rec.get('state') == 'paused':
            rb = QPushButton('继续上传')
            rb.setObjectName('ghost')
            rb.clicked.connect(lambda _=False, r=rec: self.resume_record(r))
            rl.addWidget(rb)
        db = QPushButton('删除')
        db.setObjectName('danger')
        db.clicked.connect(lambda _=False, r=rec: self.discard_record(r))
        rl.addWidget(db)
        return row

    # ---------- 上传 ----------

    def open_upload(self, mode='pano'):
        if self.worker is not None:
            QMessageBox.information(self, '正在上传', '当前有任务正在上传，请等待完成或取消后再试。')
            return
        dlg = UploadDialog(self, mode)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        v = dlg.value()
        self.start_task(v['path'], v['name'], v['ptype'])

    def start_task(self, path, name, ptype):
        if self.worker is not None:
            return
        ok = QMessageBox.question(
            self, '确认上传',
            '本次上传将扣除 1 张额度。\n\n'
            '作品创建完成后不支持退款；上传失败或主动取消会自动返还额度。\n\n'
            '是否继续？' % PRICE,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if ok != QMessageBox.StandardButton.Yes:
            return
        self.log.clear()
        self.last_url = ''
        self.set_busy(True)
        self.task_title.setText(name)
        self.bar.setValue(0)
        self._badge(self.task_badge, '正在切片 0%', 'badgeOrange')
        self.status_lb.setText('准备中…')
        self.write_log('开始处理：%s' % os.path.basename(path))
        self.worker = UploadWorker(self.api, 'new', src=path, name=name, ptype=ptype)
        self._bind_worker(self.worker)
        self.worker.start()

    def resume_record(self, rec):
        if self.worker is not None:
            return
        self.log.clear()
        self.last_url = ''
        self.set_busy(True)
        self.task_title.setText(str(rec.get('name') or '未命名作品'))
        self.bar.setValue(0)
        self._badge(self.task_badge, '恢复任务', 'badgeBlue')
        self.status_lb.setText('恢复任务…')
        self.write_log('继续上传任务 #%s：%s' % (rec.get('id'), rec.get('name')))
        self.worker = UploadWorker(self.api, 'resume', rec=rec)
        self._bind_worker(self.worker)
        self.worker.start()

    def cancel_upload(self):
        if self.worker is None:
            return
        self.cancel_btn.setEnabled(False)
        self.status_lb.setText('正在取消，额度将自动返还…')
        self.worker.cancel()

    def _bind_worker(self, w):
        w.progress.connect(self.on_progress)
        w.finished_ok.connect(self.on_finished)
        w.failed.connect(self.on_failed)
        w.finished.connect(self.on_worker_end)

    def on_progress(self, pct, msg):
        pct = max(0, min(100, int(pct)))
        self.bar.setValue(pct)
        if pct < 60:
            self._badge(self.task_badge, '正在切片 %d%%' % pct, 'badgeOrange')
        elif pct < 100:
            self._badge(self.task_badge, '正在上传 %d%%' % pct, 'badgeBlue')
        if msg:
            self.status_lb.setText(msg)
            self.write_log('[%3d%%] %s' % (pct, msg))

    def on_finished(self, res):
        url = res.get('url') or ''
        self.last_url = url
        self.bar.setValue(100)
        self._badge(self.task_badge, '已完成', 'badgeGreen')
        self.status_lb.setText('作品创建完成')
        self.write_log('作品创建完成：' + url)
        box = QMessageBox(self)
        box.setWindowTitle('上传完成')
        box.setText('作品已创建完成，可在网页中查看与管理。\n\n' + url)
        open_btn = box.addButton('打开作品', QMessageBox.ButtonRole.AcceptRole)
        box.addButton('关闭', QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn and url:
            open_url(url)
        self.refresh_quota()
        self.refresh_view()

    def on_failed(self, msg, kind):
        self.status_lb.setText('已停止')
        self._badge(self.task_badge, '已停止', 'badgeGray')
        self.write_log('失败：' + msg)
        if kind == 'auth':
            QMessageBox.warning(self, '登录已失效', '登录状态已失效，请重新登录。')
            self.do_logout()
        elif kind == 'quota':
            QMessageBox.warning(self, '额度不足', msg + '\n\n是否前往网页购买额度？')
            open_url(BUY_URL)
        elif kind == 'cancel':
            self.bar.setValue(0)
            self.write_log('任务已取消，额度已返还')
        else:
            QMessageBox.warning(self, '上传失败', msg)
        self.refresh_quota()
        self.refresh_view()

    def on_worker_end(self):
        self.worker = None
        self.set_busy(False)
        self.task_card.setVisible(False)

    # ---------- 放弃 / 退出 ----------

    def discard_record(self, rec):
        ok = QMessageBox.question(
            self, '删除任务',
            '删除后服务器上的未完成数据将被清除，已扣除的额度会自动返还。\n\n是否继续？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ok != QMessageBox.StandardButton.Yes:
            return
        try:
            bpcore.discard(self.api, rec)
            self.write_log('已删除任务 #%s，额度已返还' % rec.get('id'))
        except Exception as e:
            self.write_log('删除任务失败：%s' % e)
        self.refresh_records()
        self.refresh_quota()

    def do_logout(self):
        try:
            self.api.logout()
        except Exception:
            pass
        bpsecure.clear_session()
        self.logged_out.emit()

    def closeEvent(self, ev):
        if self.worker is not None:
            self.worker.cancel()
            self.worker.wait(5000)
        if self.works_worker is not None:
            self.works_worker.wait(3000)
        QWidget.closeEvent(self, ev)


# --------------------------------------------------------------------------
# 应用外壳
# --------------------------------------------------------------------------

class AppWindow(QMainWindow):
    def __init__(self):
        QMainWindow.__init__(self)
        self.setWindowTitle('%s v%s' % (APP_NAME, APP_VERSION))
        self.setWindowIcon(app_icon())
        self.resize(1000, 760)
        self.setMinimumSize(880, 680)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.login_page = None
        self.main_page = None
        self.show_login()

    def show_login(self):
        self.login_page = LoginPage()
        self.login_page.logged_in.connect(self.on_login)
        self.stack.addWidget(self.login_page)
        self.stack.setCurrentWidget(self.login_page)
        self.login_page.acc.setFocus()

    def on_login(self, data):
        api = data['api']
        self.main_page = MainPage(api)
        self.main_page.logged_out.connect(self.back_login)
        self.stack.addWidget(self.main_page)
        self.stack.setCurrentWidget(self.main_page)
        self.main_page.refresh_quota()
        self.main_page.write_log('已登录：%s' % api.nickname)

    def back_login(self):
        if self.main_page is not None:
            self.stack.removeWidget(self.main_page)
            self.main_page.deleteLater()
            self.main_page = None
        if self.login_page is not None:
            self.stack.removeWidget(self.login_page)
            self.login_page.deleteLater()
        self.show_login()

    def init_session(self):
        s = bpsecure.load_session()
        if not s or not s.get('token') or not s.get('secret'):
            return
        try:
            api = bpapi.BPClient(s.get('base', bpapi.DEFAULT_BASE),
                                 device_id=s.get('device_id') or bpsecure.device_id(),
                                 token=s['token'], secret=s['secret'],
                                 uid=s.get('uid', 0), nickname=s.get('nickname', ''))
            api.ping()
            api.quota()
        except Exception:
            bpsecure.clear_session()
            return
        self.main_page = MainPage(api)
        self.main_page.logged_out.connect(self.back_login)
        self.stack.addWidget(self.main_page)
        self.stack.setCurrentWidget(self.main_page)
        self.main_page.refresh_quota()
        self.main_page.write_log('已自动登录：%s' % api.nickname)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(app_icon())
    app.setStyle('Fusion')
    app.setStyleSheet(QSS)
    win = AppWindow()
    win.show()
    win.init_session()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
