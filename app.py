import os
import re
import sys
import time

from PySide6.QtCore import QItemSelectionModel, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressDialog,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget)

import core
import lyrics
import nas
import online
import speech
import style
import updater
from art_picker import ArtPicker
from duplicates import DuplicateDialog
from player import LyricList, PlaybackCard
from settings_tab import RemoteBrowser, SettingsTab

LABELS = {"title": "제목", "artist": "가수", "album": "앨범",
          "albumartist": "앨범 가수", "date": "연도", "track": "트랙", "genre": "장르"}

VERSION = "2026.6"   # 화면에 표시되는 버전 (바꿀 때 여기만 고치면 됨)
COVER_SIZE = 220     # 앨범아트 미리보기 한 변 크기 (픽셀)


def app_icon():
    """창·작업 표시줄 아이콘: assets/mp3tagger.ico (PyInstaller 번들에도 포함)"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, "assets", "mp3tagger.ico")
    return QIcon(path) if os.path.exists(path) else QIcon()


def mmss(sec):
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def natural(text):
    """2가 10보다 앞에 오도록 숫자는 숫자로 비교"""
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p)
            for p in re.split(r"(\d+)", text.casefold()) if p]


class Worker(QThread):
    """NAS·인터넷 작업 중 화면이 멈추지 않도록 별도 스레드에서 실행"""
    progress = Signal(str)

    def __init__(self, func):
        super().__init__()
        self.func, self.result, self.error = func, None, None

    def run(self):
        try:
            self.result = self.func(self)
        except Exception as e:
            self.error = str(e)


class Picker(QDialog):
    """검색 결과를 보고 하나를 고르는 창"""

    def __init__(self, parent, title, query, search, label, preview, batch=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(820, 520)
        self.search_fn, self.label, self.preview_fn = search, label, preview
        self.hits = []
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.query = QLineEdit(query)
        button = QPushButton("검색")
        button.setAutoDefault(False)
        row.addWidget(self.query)
        row.addWidget(button)
        box.addLayout(row)
        split = QSplitter()
        self.list = QListWidget()
        self.view = QPlainTextEdit(readOnly=True)
        split.addWidget(self.list)
        split.addWidget(self.view)
        box.addWidget(split)
        self.status = QLabel()
        self.status.setObjectName("hint")
        box.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        for b in buttons.buttons():
            b.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        if batch:
            buttons.button(QDialogButtonBox.Cancel).setText("이 곡 건너뛰기")
            stop = buttons.addButton("모두 중지", QDialogButtonBox.ActionRole)
            stop.setAutoDefault(False)
            stop.clicked.connect(lambda _=False: self.done(2))
        box.addWidget(buttons)
        button.clicked.connect(lambda _=False: self.search())
        self.query.returnPressed.connect(self.search)
        self.list.currentRowChanged.connect(
            lambda i: self.view.setPlainText(self.preview_fn(self.hits[i]) if i >= 0 else ""))
        self.search()

    def search(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.list.clear()
            self.hits = self.search_fn(self.query.text())
            self.list.addItems([self.label(h) for h in self.hits])
            self.status.setText(f"{len(self.hits)}건" if self.hits
                                else "결과 없음. 검색어를 바꿔 보세요.")
            if self.hits:
                self.list.setCurrentRow(0)
        except Exception as e:
            self.status.setText(f"검색 실패: {e}")
        finally:
            QApplication.restoreOverrideCursor()

    def selected(self):
        if self.exec() == QDialog.Accepted and self.list.currentRow() >= 0:
            return self.hits[self.list.currentRow()]
        return None


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"음악 태그·자막 편집기 {VERSION}")
        self.resize(1200, 720)
        self.items, self.current, self.cover = [], [], None
        self.dirty, self.lyrics_before = False, ""
        self.remotes = []  # WebDAV 접속 목록
        self.sort_column, self.sort_reverse = -1, False
        self.check_thread = None   # 업데이트 확인 스레드 (켜질 때 확인하면 생긴다)

        root = QWidget()
        center = QWidget()   # 업데이트 알림 막대 + 탭
        center_lay = QVBoxLayout(center)
        center_lay.setContentsMargins(14, 10, 14, 0)
        center_lay.setSpacing(0)
        self.banner = updater.UpdateBanner(center, VERSION)
        center_lay.addWidget(self.banner)
        self.tabs = QTabWidget()
        self.tabs.addTab(root, "편집")
        center_lay.addWidget(self.tabs, 1)
        self.setCentralWidget(center)
        box = QVBoxLayout(root)
        box.setContentsMargins(14, 14, 14, 10)
        box.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.path = QLineEdit(placeholderText=r"폴더 경로  예) D:\Music  또는  \\NAS이름\music")
        self.path.returnPressed.connect(lambda: self.load_folder(self.path.text()))
        top.addWidget(self.path)
        top.addWidget(self.button("불러오기", lambda: self.load_folder(self.path.text()), primary=True))
        for text, fn in (("폴더 찾기", self.browse), ("파일 열기", self.open_files)):
            top.addWidget(self.button(text, fn))
        box.addLayout(top)

        split = QSplitter()
        box.addWidget(split, 1)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["파일명", "제목", "가수", "앨범", "길이", "자막"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.show_selection)
        self.table.itemDoubleClicked.connect(self.play_row)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.table_menu)
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self.sort_by)
        # 왼쪽: 곡 표 + 그 아래 파일 정리 버튼(삭제·중복 찾기)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(6)
        left_lay.addWidget(self.table, 1)
        file_row = QHBoxLayout()
        file_row.setSpacing(6)
        self.delete_button = self.button("선택한 곡 삭제", self.delete_selected)
        self.delete_button.setToolTip(
            "선택한 곡을 목록에서 지웁니다.\n"
            "확인 창에서 [파일도 삭제]를 누르면 원본 파일과 .lrc 자막까지 지웁니다.\n"
            "(표에서 Delete 키나 우클릭으로도 됩니다)")
        self.dup_button = self.button("중복 파일 찾기", self.find_duplicates)
        self.dup_button.setToolTip(
            "현재 목록에서 같은 곡을 찾아 보고, 체크한 파일을 원본째 삭제할 수 있습니다")
        file_row.addWidget(self.delete_button)
        file_row.addWidget(self.dup_button)
        file_row.addStretch(1)
        left_lay.addLayout(file_row)
        split.addWidget(left)

        # 오른쪽 패널: 표지·재생 / 태그 / 자막(가사) 세 블록.
        # 블록 사이 HANDL을 끌어 높이를 조절하고, 제목의 ▲▼로 순서를 바꾼다 (설정에 저장됨).
        side = QWidget()
        side.setObjectName("sideInner")
        self.panel = QSplitter(Qt.Vertical)
        self.panel.setHandleWidth(8)
        self.panel.setChildrenCollapsible(False)
        self.block_buttons = {}   # 블록 key → (▲ 버튼, ▼ 버튼)
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(8, 8, 8, 8)
        side_lay.addWidget(self.panel)

        def move_btn(text, tip, fn):
            b = QPushButton(text)
            b.setObjectName("mini")
            b.setFixedSize(26, 24)
            b.setToolTip(tip)
            # clicked는 체크 상태(False)를 첫 인수로 보내므로 _로 받아 버린다
            # (그대로 넘기면 블록 키 대신 False가 들어가 이동이 실패한다)
            b.clicked.connect(lambda _=False: fn())
            return b

        def card(key, title):
            """패널 블록 하나: 제목과 ▲▼ 이동 버튼이 담긴 제목행, 그 아래 내용"""
            frame = QFrame()
            frame.setObjectName("card")
            frame.setProperty("blockKey", key)
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(10, 8, 10, 10)
            lay.setSpacing(7)
            head = QHBoxLayout()
            head.setSpacing(4)
            heading = QLabel(title)
            heading.setObjectName("sectionTitle")
            head.addWidget(heading)
            head.addStretch(1)
            up = move_btn("▲", "이 블록을 위로 이동합니다", lambda k=key: self.move_block(k, -1))
            down = move_btn("▼", "이 블록을 아래로 이동합니다", lambda k=key: self.move_block(k, 1))
            head.addWidget(up)
            head.addWidget(down)
            self.block_buttons[key] = (up, down)
            lay.addLayout(head)
            self.panel.addWidget(frame)
            return lay

        def field_label(text):
            lab = QLabel(text)
            lab.setObjectName("fieldLabel")
            return lab

        # ① 표지·재생: 큰 앨범아트 + 옆에 [재생|자막] 탭 + 아래 앨범아트 버튼 행
        cover_lay = card("cover", "표지·재생")
        cover_row = QHBoxLayout()
        cover_row.setSpacing(10)
        self.cover_label = QLabel("곡을 선택하세요")
        self.cover_label.setObjectName("coverBox")
        self.cover_label.setAlignment(Qt.AlignCenter)
        self.cover_label.setFixedSize(COVER_SIZE, COVER_SIZE)
        cover_row.addWidget(self.cover_label)
        self.side_tabs = QTabWidget()
        self.playback = PlaybackCard(self)
        self.playback.layout().setContentsMargins(8, 10, 8, 8)
        self.side_tabs.addTab(self.playback, "재생")
        self.lyric_list = LyricList(self)
        self.side_tabs.addTab(self.lyric_list, "자막")
        self.playback.on_line = self.show_playing_line   # 재생 중 지금 줄을 목록·자막 카드에 보여줌
        cover_row.addWidget(self.side_tabs, 1)
        cover_lay.addLayout(cover_row)
        art_row = QHBoxLayout()
        art_row.setSpacing(6)
        art_row.addWidget(self.button("앨범아트 선택", self.pick_cover), 1)
        art_row.addWidget(self.button("인터넷 앨범아트 검색", self.find_art), 1)
        art_row.addWidget(self.button("앨범아트 자동 넣기 (일괄)", self.batch_art), 1)
        cover_lay.addLayout(art_row)

        # ② 태그
        tags = card("tags", "태그")
        self.edits = {}

        def edit(key):
            e = QLineEdit()
            e.textEdited.connect(self.mark)
            self.edits[key] = e
            return e

        grid = QGridLayout()
        grid.setSpacing(6)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        r = 0
        for key in ("title", "artist", "album", "albumartist"):
            grid.addWidget(field_label(LABELS[key]), r, 0)
            grid.addWidget(edit(key), r, 1, 1, 3)
            r += 1
        grid.addWidget(field_label(LABELS["date"]), r, 0)   # 연도·트랙은 한 줄에
        grid.addWidget(edit("date"), r, 1)
        grid.addWidget(field_label(LABELS["track"]), r, 2)
        grid.addWidget(edit("track"), r, 3)
        r += 1
        grid.addWidget(field_label(LABELS["genre"]), r, 0)
        grid.addWidget(edit("genre"), r, 1, 1, 3)
        tags.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.button("인터넷 태그 검색", self.find_tags))
        row.addWidget(self.button("태그 자동 채우기 (일괄)", self.batch_tags))
        tags.addLayout(row)
        # 켜져 있으면 태그 검색으로 지정할 때 파일 이름도 '가수 - 제목'으로 바꾼다
        # (트랙번호는 넣지 않는다)
        self.rename_tags = QCheckBox("파일명도 '가수 - 제목'으로 바꾸기")
        self.rename_tags.setChecked(True)
        self.rename_tags.setToolTip(
            "[인터넷 태그 검색]이나 [태그 자동 채우기]로 태그를 지정하면 파일 이름도\n"
            "가수 - 제목으로 바꿉니다. 트랙번호는 넣지 않으며, 같은 이름이 있으면\n"
            "(2), (3)…을 붙입니다. 같은 이름의 .lrc 자막도 함께 바뀝니다.")
        tags.addWidget(self.rename_tags)

        # ③ 자막(가사): 재생 중 지금 줄 표시 + 편집 상자 + 검색·생성·저장 버튼
        # (줄 목록은 위 [자막] 탭에 있음)
        lyrics_lay = card("lyrics", "자막(가사)")
        self.lyrics_now = QLabel()
        self.lyrics_now.setObjectName("nowPlaying")
        self.lyrics_now.hide()   # 재생을 시작하면 지금 줄이 보인다
        lyrics_lay.addWidget(self.lyrics_now)
        self.lyrics = QPlainTextEdit()
        self.lyrics.textChanged.connect(self.mark)
        self.lyrics.textChanged.connect(self.lyric_list.refresh)
        self.lyric_list.refresh()   # 시작 때부터 목록(또는 안내 줄)을 보여준다
        self.lyrics.setMinimumHeight(96)
        lyrics_lay.addWidget(self.lyrics)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.button("인터넷 자막 검색", self.find_lyrics))
        row.addWidget(self.button("음성인식 생성", self.make_lyrics))
        lyrics_lay.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.button("저장", self.save, primary=True))
        self.lrc = QCheckBox(".lrc 파일도 함께 저장")
        self.lrc.setChecked(True)
        row.addWidget(self.lrc)
        row.addStretch(1)
        lyrics_lay.addLayout(row)
        lyrics_lay.addWidget(
            self.button("선택한 곡에 인터넷 자막 자동 넣기 (일괄)", self.batch_lyrics))

        self.apply_panel_state(nas.load_settings())
        split.addWidget(side)
        split.setSizes([660, 540])
        self.settings = SettingsTab(self)
        self.tabs.addTab(self.settings, "설정")

        ver = QLabel(f"버전 {VERSION}")
        ver.setObjectName("versionLabel")
        self.statusBar().addPermanentWidget(ver)
        self.check_update()

    def button(self, text, fn, primary=False):
        b = QPushButton(text)
        if primary:
            b.setProperty("primary", "true")
        b.clicked.connect(lambda _=False: fn())
        return b

    # ---------- 자동 업데이트 확인 ----------
    def check_update(self):
        """켜질 때 새 버전을 확인한다 (별도 스레드라 화면이 멈추지 않고, 실패하면 조용히 넘어감)"""
        if not nas.load_settings().get("update_auto", True):
            return
        self.check_thread = updater.CheckThread(VERSION, self)
        self.check_thread.done.connect(self.update_found)
        self.check_thread.fail.connect(lambda _msg: None)   # 인터넷이 없으면 알려지지만 않는다
        self.check_thread.start()

    def update_found(self, info):
        """더 최신 버전이 있고 [다음에]로 건너뛰지 않았으면 탭 위 알림 막대를 보여준다"""
        skip = nas.load_settings().get("update_skip") or ""
        if info.get("newer") and info.get("tag") != skip:
            self.banner.show_update(info)

    # ---------- 오른쪽 패널 블록 (순서·높이는 설정에 저장) ----------
    def panel_state(self):
        """현재 블록 순서와 높이 - [설정 저장] 때 같이 저장된다"""
        return {"panel_order": [self.panel.widget(i).property("blockKey")
                                for i in range(self.panel.count())],
                "panel_split": [self.panel.widget(i).size().height()
                                for i in range(self.panel.count())]}

    def apply_panel_state(self, s):
        """저장된 블록 순서·높이를 적용한다 (없으면 기본: 표지·재생 → 태그 → 자막)"""
        keys = ("cover", "tags", "lyrics")
        order = [k for k in (s.get("panel_order") or []) if k in keys]
        order += [k for k in keys if k not in order]
        frames = {self.panel.widget(i).property("blockKey"): self.panel.widget(i)
                  for i in range(self.panel.count())}
        for k in order:
            frame = frames[k]
            frame.setParent(None)   # 스플리터에서 빼고 (참은 유지)
            self.panel.addWidget(frame)
        try:
            sizes = [int(x) for x in (s.get("panel_split") or [])]
        except (TypeError, ValueError):
            sizes = []
        if len(sizes) == len(keys) and all(x > 0 for x in sizes):
            self.panel.setSizes(sizes)
        self.update_block_buttons()

    def move_block(self, key, delta):
        """▲▼ 버튼: 블록 두 개의 자리를 바꾼다 (높이는 따라다님)"""
        widgets = [self.panel.widget(i) for i in range(self.panel.count())]
        keys = [x.property("blockKey") for x in widgets]
        i = keys.index(key)
        j = i + delta
        if not 0 <= j < len(widgets):
            return
        heights = [x.size().height() for x in widgets]
        keys[i], keys[j] = keys[j], keys[i]
        widgets[i], widgets[j] = widgets[j], widgets[i]
        heights[i], heights[j] = heights[j], heights[i]
        for x in widgets:
            x.setParent(None)
        for x in widgets:
            self.panel.addWidget(x)
        self.panel.setSizes(heights)
        self.update_block_buttons()

    def update_block_buttons(self):
        """맨 위 블록의 ▲, 맨 아래 블록의 ▼는 회색으로"""
        order = [self.panel.widget(i).property("blockKey")
                 for i in range(self.panel.count())]
        for key, (up, down) in self.block_buttons.items():
            i = order.index(key)
            up.setEnabled(i > 0)
            down.setEnabled(i < len(order) - 1)

    def show_playing_line(self, idx):
        """재생 중 지금 줄: 자막 탭 목록에서 하이라이트하고 자막(가사) 카드에도 보여준다"""
        self.lyric_list.highlight(idx)
        pairs = self.playback.pairs
        if self.playback.path and 0 <= idx < len(pairs):
            _no, body, ms = pairs[idx]
            self.lyrics_now.setText(f"▶ 지금 줄  {mmss(ms // 1000)}  {body or '(내용 없음)'}")
            self.lyrics_now.show()
        else:
            self.lyrics_now.hide()

    def mark(self, *_):
        self.dirty = True

    def run(self, message, func, total=0):
        dlg = QProgressDialog(message, "중지", 0, total, self)
        dlg.setWindowTitle("Mp3Tagger")   # 정해진 제목이 없으면 프로세스 이름이 보인다
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoReset(False)
        dlg.setAutoClose(False)
        worker = Worker(func)
        count = [0]
        label = [message]
        stopping = [False]
        start = time.monotonic()

        def show_label():
            """안내 글자. 3초 이상 걸리면 경과 시간을 붙여 멈춘 것처럼 보이지 않게 한다"""
            text = label[0]
            secs = int(time.monotonic() - start)
            if secs >= 3 and not stopping[0]:
                text += f"  ({secs}초 경과)"
            dlg.setLabelText(text)

        def step(text):
            label[0] = text
            show_label()
            if total:
                dlg.setValue(min(count[0], total))   # 끝낸 곡 수만큼 막대가 움직인다
                count[0] += 1

        worker.progress.connect(step)
        dlg.canceled.connect(worker.requestInterruption)
        dlg.show()
        worker.start()
        shown_secs = -1
        while not worker.wait(30):
            QApplication.processEvents()
            if worker.isInterruptionRequested() and not stopping[0]:
                stopping[0] = True
                label[0] = "중지 요청: 현재 곡까지 처리하고 멈춥니다..."
                show_label()
            secs = int(time.monotonic() - start)
            if secs != shown_secs:
                shown_secs = secs
                show_label()
        QApplication.processEvents()   # 늦게 도착한 진행 갱신을 먼저 받아 낸다
        if total:
            dlg.setValue(total)   # 전부 끝났음을 100%로 보여 준다
        QApplication.processEvents()
        dlg.canceled.disconnect()
        dlg.close()
        dlg.deleteLater()
        if worker.error:
            QMessageBox.warning(self, "오류", worker.error)
        return worker.result

    # ---------- 목록 ----------
    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "음악 폴더", self.path.text())
        if d:
            self.path.setText(os.path.normpath(d))
            self.load_folder(d)

    def open_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "음악 파일 선택", "",
            "음악 파일 (" + " ".join("*" + e for e in core.EXTS) + ")")
        if files:
            self.load(lambda: [os.path.normpath(f) for f in files])

    def load_folder(self, folder):
        folder = folder.strip().strip('"')
        if not os.path.isdir(folder):
            QMessageBox.warning(self, "폴더 없음",
                                "폴더를 열 수 없습니다.\nNAS는 탐색기에서 먼저 접속(로그인)한 뒤 다시 시도하세요.")
            return
        self.load(lambda: core.scan(folder))

    def load(self, paths):
        self.ask_save()

        def work(w):
            out, failed = [], 0
            w.progress.emit("파일 가져오는 중...")
            for p in paths():
                if w.isInterruptionRequested():
                    break
                w.progress.emit(f"읽는 중 ({len(out) + 1}) {os.path.basename(p)}")
                try:
                    out.append(core.read(p))
                except Exception:
                    failed += 1
            return out, failed

        result = self.run("파일 찾는 중...", work)
        if result is None:
            return
        self.table.clearSelection()
        self.table.setRowCount(0)
        self.items, failed = result
        self.sort_column = -1
        self.table.horizontalHeader().setSortIndicatorShown(False)
        self.table.setRowCount(len(self.items))
        for row in range(len(self.items)):
            self.fill_row(row)
        self.show_selection()
        self.statusBar().showMessage(f"{len(self.items)}곡, 읽기 실패 {failed}개")

    def fill_row(self, row):
        i = self.items[row]
        lyr = i["lyrics"]
        state = "동기화" if core.parse_lrc(lyr) else "일반" if lyr else ""
        values = [os.path.basename(i["path"]), i["title"], i["artist"], i["album"],
                  mmss(i["duration"]), state]
        for col, v in enumerate(values):
            self.table.setItem(row, col, QTableWidgetItem(v))

    def sort_by(self, column):
        """표 제목 클릭: 오름차순, 다시 누르면 내림차순"""
        self.ask_save()
        self.sort_reverse = column == self.sort_column and not self.sort_reverse
        self.sort_column = column
        selected = {self.items[r]["path"] for r in self.rows()}

        def key(i):
            if column == 4:
                return i["duration"]
            if column == 5:
                return 2 if core.parse_lrc(i["lyrics"]) else 1 if i["lyrics"] else 0
            if column == 0:
                return natural(os.path.basename(i["path"]))
            return natural(i[("title", "artist", "album")[column - 1]])

        self.items.sort(key=key, reverse=self.sort_reverse)
        model = self.table.selectionModel()
        self.table.blockSignals(True)
        self.table.clearSelection()
        for row, item in enumerate(self.items):
            self.fill_row(row)
            if item["path"] in selected:
                model.select(self.table.model().index(row, 0),
                             QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.table.blockSignals(False)
        self.table.viewport().update()
        header = self.table.horizontalHeader()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(column, Qt.DescendingOrder if self.sort_reverse else Qt.AscendingOrder)
        self.show_selection()

    def rows(self):
        return sorted({x.row() for x in self.table.selectedIndexes()})

    def show_selection(self):
        self.ask_save()
        self.current = self.rows()
        items = [self.items[r] for r in self.current]
        for key, e in self.edits.items():
            values = {i[key] for i in items}
            e.setText(values.pop() if len(values) == 1 else "")
            e.setPlaceholderText("<여러 값 - 입력하면 모두 변경>" if len(values) > 1 else "")
            e.setModified(False)
        single = len(items) == 1
        self.lyrics.setPlainText(items[0]["lyrics"] if single else "")
        self.lyrics.setEnabled(single)
        self.lyrics_before = self.lyrics.toPlainText()
        self.playback.set_track(items[0]["path"] if single else None)
        self.lyrics_now.hide()   # 새 곡 → 이전 곡의 지금 줄 표시는 거둔다
        self.cover = None
        self.cover_label.setPixmap(QPixmap())
        if single:
            data = core.cover_data(items[0]["path"]) if items[0]["has_cover"] else b""
            pixmap = QPixmap()
            if data and pixmap.loadFromData(data):
                self.cover_label.setPixmap(
                    pixmap.scaled(COVER_SIZE, COVER_SIZE, Qt.KeepAspectRatio,
                                  Qt.SmoothTransformation))
            else:
                self.cover_label.setText("아트 있음" if data else "아트 없음")
        else:
            self.cover_label.setText(f"{len(items)}곡 선택")
        self.dirty = False

    def ask_save(self):
        if self.dirty and self.current:
            self.dirty = False
            if QMessageBox.question(self, "저장", "변경한 내용을 저장할까요?") == QMessageBox.Yes:
                self.save(refresh=False)

    def play_row(self, _item):
        """노래 줄 더블클릭: 그 곡을 재생한다 (곡이 없으면 그냥 넘어간다)"""
        self.playback.play_now()

    # ---------- 파일 정리 (삭제·중복·이름 바꾸기) ----------
    def table_menu(self, pos):
        """곡 목록 우클릭 메뉴"""
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        if index.row() not in self.rows():
            self.table.selectRow(index.row())
        menu = QMenu(self)
        menu.addAction("선택한 곡 삭제...").triggered.connect(
            lambda _=False: self.delete_selected())
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def keyPressEvent(self, event):
        # 표에서 Delete 키 → 선택한 곡 삭제
        if (event.key() == Qt.Key.Key_Delete and self.table.hasFocus()
                and self.table.state() != QAbstractItemView.EditingState):
            self.delete_selected()
            return
        super().keyPressEvent(event)

    def stop_playing(self, paths):
        """지우려는 곡이 지금 재생 중이면 멈추고, 파일 잠금이 풀릴 때까지 기다린다
        (Windows 에서 파일이 잠겨 있으면 삭제가 WinError 32 로 실패한다)"""
        self.release_playing(paths)

    def remove_items(self, paths):
        """지운 곡을 목록(self.items)과 표에서 뺀다. 재생 중이던 곡이면 멈추고 선택을 다시 그린다"""
        dead = {os.path.normcase(p) for p in paths}
        self.stop_playing(paths)
        self.current = []
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        self.items = [i for i in self.items if os.path.normcase(i["path"]) not in dead]
        self.table.setRowCount(len(self.items))
        for row in range(len(self.items)):
            self.fill_row(row)
        self.show_selection()
        self.statusBar().showMessage(f"{len(self.items)}곡")

    def delete_selected(self):
        """선택한 곡을 목록에서 지우고, 원하면 원본 파일(.lrc 포함)도 지운다"""
        self.ask_save()
        rows = self.rows()
        if not rows:
            QMessageBox.information(self, "안내", "삭제할 곡을 선택하세요.")
            return
        paths = [self.items[r]["path"] for r in rows]
        names = "\n".join(os.path.basename(p) for p in paths[:10])
        more = f"\n... 외 {len(paths) - 10}개" if len(paths) > 10 else ""
        box = QMessageBox(self)
        box.setWindowTitle("곡 삭제")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"선택한 {len(paths)}곡을 목록에서 삭제합니다.")
        box.setInformativeText(
            "[파일도 삭제]를 누르면 원본 파일을 완전히 지웁니다 (휴지통으로 가지 않으며 되돌릴 수 없음).\n"
            "같은 이름의 .lrc 자막 파일도 함께 지웁니다.\n\n" + names + more)
        only_list = box.addButton("목록에서만 삭제", QMessageBox.AcceptRole)
        with_files = box.addButton("파일도 삭제", QMessageBox.DestructiveRole)
        cancel = box.addButton("취소", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked not in (only_list, with_files):
            return
        gone, errors = paths, []
        if clicked is with_files:
            self.stop_playing(paths)
            result = self.run("파일 삭제 중...", lambda w: core.delete_files(paths, w), len(paths))
            if result is None:
                return
            gone, errors = result
        self.remove_items(gone)
        self.statusBar().showMessage(
            f"{len(gone)}곡 삭제" + (f", 실패 {len(errors)}개" if errors else ""))
        if errors:
            QMessageBox.warning(self, "일부 삭제 실패", "\n".join(errors[:15]))

    def find_duplicates(self):
        """현재 목록에서 중복 곡을 찾아 보여주고, 체크한 파일을 원본째 삭제할 수 있게 한다"""
        if not self.items:
            QMessageBox.information(self, "안내", "먼저 폴더나 파일을 불러오세요.")
            return
        self.ask_save()
        DuplicateDialog(self).exec()

    def rename_remote(self, old, new):
        """WebDAV로 받아 둔 파일의 이름이 바뀌면 추적 정보도 따라 옮긴다"""
        for client in self.remotes:
            client.rename(old, new)

    def release_playing(self, paths):
        """이름을 바꾸거나 지울 파일을 재생 카드가 잡고 있으면 놓아 준다.
        (Windows 는 플레이어가 연 파일의 이름을 바꾸거나 지울 수 없다. WinError 32)
        실제로 놓았으면 True 를 돌려준다."""
        if not self.playback.path:
            return False
        targets = {os.path.normcase(p) for p in paths}
        if os.path.normcase(self.playback.path) in targets:
            return self.playback.release()
        return False

    def rename_after_tags(self, row, artist, title):
        """태그 검색으로 정한 가수·제목에 맞춰 파일 이름을 '가수 - 제목.ext'로 바꾼다 (트랙번호 없음)"""
        item = self.items[row]
        old = item["path"]
        # 재생 카드가 이 곡을 열고 있으면 먼저 놓아야 이름을 바꿀 수 있다
        was_playing = self.release_playing([old])
        try:
            new = core.rename_by_tags(old, artist, title)
        except OSError as e:
            if was_playing:
                self.playback.set_track(old)   # 이름을 못 바꿨으면 원래 곡으로 되돌린다
            self.statusBar().showMessage(f"파일 이름을 바꾸지 못했습니다: {e}")
            return
        if new == old:
            if was_playing:
                self.playback.set_track(old)
            return
        self.rename_remote(old, new)
        item["path"] = new
        self.fill_row(row)
        if os.path.normcase(self.playback.path) == os.path.normcase(old):
            self.playback.set_track(new)   # 재생 카드가 새 경로를 보게 한다
        self.statusBar().showMessage(f"파일 이름을 바꿨습니다: {os.path.basename(new)}")

    # ---------- NAS (WebDAV) ----------
    def open_remote(self, client, folder):
        self.ask_save()
        dlg = RemoteBrowser(self, client, folder)
        if not dlg.ok or not dlg.exec():
            client.close()
            return
        self.remotes.append(client)
        self.tabs.setCurrentIndex(0)

        def paths():
            for remote, sig, lrc in dlg.chosen:
                yield client.download(remote, sig, lrc)

        self.load(paths)

    def push(self, path):
        for client in self.remotes:
            client.push(path)

    # ---------- 편집 ----------
    def one(self):
        if len(self.current) != 1:
            QMessageBox.information(self, "안내", "곡을 하나만 선택하세요.")
            return None
        return self.items[self.current[0]]

    def pick_cover(self):
        if not self.current:
            return
        f, _ = QFileDialog.getOpenFileName(self, "앨범아트", "", "이미지 (*.jpg *.jpeg *.png)")
        if f:
            with open(f, "rb") as fh:
                self.set_new_cover(fh.read())

    def tag_sources(self):
        """설정 탭에서 고른 곡 태그 검색 사이트"""
        return self.settings.values()["tag_sources"]

    def tag_picker(self, item, title, batch=False):
        sources = self.tag_sources()
        return Picker(
            self, title, " ".join(online.guess(item)).strip(),
            lambda q: online.rank_tags(item, online.search_tags(q, sources)),
            lambda h: f"{h['artist']} - {h['title']} "
                      f"({mmss(h['duration']) if h.get('duration') else '길이 모름'})",
            lambda h: "\n".join(f"{v}: {h[k]}" for k, v in LABELS.items()), batch)

    def ask_overwrite(self, what):
        """일괄 넣기 전에 묻는다: 이미 값이 있는 곡도 덮어쓸지"""
        return QMessageBox.question(
            self, "덮어쓰기",
            f"이미 {what}이(가) 있는 곡도 인터넷에서 찾은 것으로 바꾸시겠습니까?\n"
            "[아니오]를 누르면 있는 곡은 그대로 두고 건너뜁니다.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def batch_tags(self):
        """빈 태그를 인터넷에서 찾아 채움. 확실한 곡은 자동, 애매한 곡은 직접 선택"""
        self.ask_save()
        rows = self.rows()
        if not rows:
            QMessageBox.information(self, "안내", "곡을 선택하세요.")
            return
        overwrite = self.ask_overwrite("태그")
        targets = [(r, self.items[r]) for r in rows
                   if overwrite or not all(self.items[r][k] for k in LABELS)]
        if not targets:
            QMessageBox.information(self, "안내", "태그가 빠진 곡을 선택하세요. (이미 있는 값은 바꾸지 않습니다)")
            return
        sources = self.tag_sources()
        if not sources:
            QMessageBox.information(self, "안내", "설정에서 곡 태그 검색 사이트를 하나 이상 선택하세요.")
            return

        def search(w):
            chosen, ask, missed = [], [], []
            for r, item in targets:
                if w.isInterruptionRequested():
                    break
                name = os.path.basename(item["path"])
                w.progress.emit(name)
                try:
                    hits = online.search_tags(" ".join(online.guess(item)).strip(), sources)
                    hit = online.sure_tag(item, hits)
                    if hit:
                        chosen.append((r, item, hit))
                    else:
                        ask.append((r, item))
                except Exception as e:
                    missed.append(f"{name} ({e})")
            return chosen, ask, missed

        found = self.run("태그 검색 중...", search, len(targets))
        if found is None:
            return
        chosen, ask, missed = found
        for number, (r, item) in enumerate(ask, 1):
            picker = self.tag_picker(
                item, f"직접 선택 {number}/{len(ask)}: {os.path.basename(item['path'])}", True)
            hit = picker.selected()
            if hit:
                chosen.append((r, item, hit))
            elif picker.result() == 2:
                break
            else:
                missed.append(f"{os.path.basename(item['path'])} (건너뜀)")

        rename = self.rename_tags.isChecked()   # 작업 중에도 바뀌지 않게 미리 읽어 둔다
        # 저장 작업은 다른 스레드에서 돌므로, 이름을 바꿀 곡을 재생 카드가 잡고 있으면
        # 지금(메인 스레드) 놓아 둔다. 끝나면 아래 show_selection 이 새 경로로 다시 연다.
        if rename:
            self.release_playing([item["path"] for _r, item, _hit in chosen])

        def save(w):
            done = {}
            for r, item, hit in chosen:
                if w.isInterruptionRequested():
                    break
                name = os.path.basename(item["path"])
                w.progress.emit(f"저장 중: {name}")
                try:
                    fields = {k: hit[k] for k in LABELS if hit[k] and (overwrite or not item[k])}
                    cover = None
                    if hit["art"] and (overwrite or not item["has_cover"]):
                        try:
                            cover = online.download(hit["art"])
                        except Exception:
                            pass  # 그림을 못 받아도 태그는 저장
                    path = item["path"]
                    core.write(path, fields, cover)
                    if rename:
                        # 태그를 저장한 뒤 파일 이름도 '가수 - 제목'으로 (트랙번호 없음)
                        artist = fields.get("artist") or item["artist"]
                        title = fields.get("title") or item["title"]
                        try:
                            new = core.rename_by_tags(path, artist, title)
                        except OSError as e:
                            new = path
                            missed.append(f"{name}: 태그는 저장했지만 이름을 바꾸지 못했습니다 ({e})")
                        if new != path:
                            self.rename_remote(path, new)
                            item["path"] = new
                            path = new
                    self.push(path)
                    done[r] = core.read(path)
                except Exception as e:
                    missed.append(f"{name} ({e})")
            return done

        done = self.run("태그 저장 중...", save, len(chosen)) if chosen else {}
        for r, info in (done or {}).items():
            self.items[r] = info
            self.fill_row(r)
        self.show_selection()
        QMessageBox.information(
            self, "완료",
            f"{len(done or {})}곡의 태그를 채웠습니다. 실패·건너뜀 {len(missed)}곡\n" + "\n".join(missed[:15]))

    def find_tags(self):
        item = self.one()
        if not item:
            return
        row = self.current[0]
        hit = self.tag_picker(item, "인터넷 태그 검색").selected()
        if not hit:
            return
        for key, e in self.edits.items():
            if hit[key]:
                e.setText(hit[key])
                e.setModified(True)
        if hit["art"]:
            data = self.run("앨범아트 받는 중...", lambda w: online.download(hit["art"]))
            if data:
                self.set_new_cover(data)
        self.mark()
        if self.rename_tags.isChecked():
            # 고른 검색 결과(가수·제목)에 맞춰 파일 이름도 바꾼다
            self.rename_after_tags(row, hit["artist"] or item["artist"],
                                   hit["title"] or item["title"])

    # ---------- 앨범아트 ----------
    def art_options(self):
        s = self.settings.values()
        return {"source": s["art_source"], "country": s["art_country"], "size": s["art_size"]}

    def set_new_cover(self, data):
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            QMessageBox.warning(self, "오류", "이미지를 읽을 수 없습니다.")
            return
        self.cover = data
        self.cover_label.setPixmap(
            pixmap.scaled(COVER_SIZE, COVER_SIZE, Qt.KeepAspectRatio,
                          Qt.SmoothTransformation))
        self.mark()

    def find_art(self):
        if not self.current:
            QMessageBox.information(self, "안내", "곡을 선택하세요.")
            return
        item = self.items[self.current[0]]
        options = self.art_options()
        # 여러 곡이면 앨범 단위로 검색
        query = online.art_query(item, options["source"], len(self.current) > 1)
        hit = ArtPicker(self, query, options).selected()
        if not hit:
            return
        data = self.run("앨범아트 받는 중...", lambda w: online.download(hit["art"]))
        if data:
            self.set_new_cover(data)

    def batch_art(self):
        self.ask_save()
        rows = self.rows()
        if not rows:
            QMessageBox.information(self, "안내", "곡을 선택하세요.")
            return
        overwrite = self.ask_overwrite("앨범아트")
        targets = [(r, self.items[r]) for r in rows
                   if overwrite or not self.items[r]["has_cover"]]
        if not targets:
            QMessageBox.information(self, "안내", "앨범아트가 없는 곡을 선택하세요.")
            return
        options = self.art_options()

        def work(w):
            done, missed = {}, []
            for r, item in targets:
                if w.isInterruptionRequested():
                    break
                name = os.path.basename(item["path"])
                w.progress.emit(name)
                try:
                    query = online.art_query(item, options["source"])
                    hit = online.best_art(item, online.search_art(query, **options))
                    if not hit:
                        missed.append(name)
                        continue
                    data = online.download(hit["art"])
                    if not data.startswith((b"\xff\xd8", b"\x89PNG")):
                        raise ValueError("이미지가 아닙니다")
                    core.write(item["path"], cover=data)
                    self.push(item["path"])
                    done[r] = core.read(item["path"])
                except Exception as e:
                    missed.append(f"{name} ({e})")
            return done, missed

        done, missed = self.run("앨범아트 검색 중...", work, len(targets))
        for r, info in done.items():
            self.items[r] = info
            self.fill_row(r)
        self.show_selection()
        QMessageBox.information(
            self, "완료",
            f"{len(done)}곡에 앨범아트를 넣었습니다. 실패 {len(missed)}곡\n" + "\n".join(missed[:15]))

    def find_lyrics(self):
        item = self.one()
        if not item:
            return
        sources = self.settings.values()["lyric_sources"]
        if not sources:
            QMessageBox.information(self, "안내", "설정에서 자막 검색 사이트를 하나 이상 선택하세요.")
            return
        artist, title = online.guess(item)

        def search(query):
            def work(w):
                hits, failed = lyrics.search(sources, query=query)
                if not hits and title and query != title:
                    hits, failed = lyrics.search(sources, query=title)  # 제목만으로 다시
                return hits, failed

            hits, failed = self.run("자막 검색 중...", work) or ([], [])
            self.statusBar().showMessage("검색 실패: " + ", ".join(failed) if failed else "")
            if not hits and failed:
                raise RuntimeError("접속 실패: " + ", ".join(failed))
            return hits

        hit = Picker(
            self, "인터넷 자막 검색", f"{artist} {title}".strip(), search,
            lambda h: (f"{'[동기화] ' if h.get('syncedLyrics') else '[일반] '}[{h['source']}] "
                       f"{h.get('artistName')} - {h.get('trackName')}"
                       + (f" ({mmss(h['duration'])})" if h.get("duration") else "")),
            lambda h: h.get("syncedLyrics") or h.get("plainLyrics")).selected()
        if hit:
            self.lyrics.setPlainText(hit.get("syncedLyrics") or hit.get("plainLyrics"))

    def make_lyrics(self):
        item = self.one()
        if not item:
            return
        text = self.run("음성인식 중입니다. 곡당 몇 분 걸릴 수 있습니다.\n(처음에는 모델을 내려받습니다)",
                        lambda w: speech.transcribe(item["path"]))
        if text:
            self.lyrics.setPlainText(text)

    def save(self, refresh=True):
        rows = list(self.current)
        if not rows:
            return
        # 사용자가 실제로 바꾼 항목만 저장
        fields = {k: e.text() for k, e in self.edits.items() if e.isModified()}
        text = self.lyrics.toPlainText()
        lyrics = text if len(rows) == 1 and text != self.lyrics_before else None
        cover, lrc = self.cover, self.lrc.isChecked()
        paths = [(r, self.items[r]["path"]) for r in rows]

        def work(w):
            done, errors = {}, []
            for r, p in paths:
                if w.isInterruptionRequested():
                    break
                w.progress.emit(f"저장 중: {os.path.basename(p)}")
                try:
                    core.write(p, fields, cover, lyrics, lrc)
                    self.push(p)
                    done[r] = core.read(p)
                except Exception as e:
                    errors.append(f"{os.path.basename(p)}: {e}")
            return done, errors

        self.dirty = False
        done, errors = self.run("저장 중...", work, len(paths))
        for r, info in done.items():
            self.items[r] = info
            self.fill_row(r)
        self.statusBar().showMessage(f"{len(done)}곡 저장")
        if errors:
            self.dirty = refresh
            QMessageBox.warning(self, "저장 실패", "\n".join(errors[:15]))
        elif refresh and self.rows() == rows:
            self.show_selection()

    def batch_lyrics(self):
        self.ask_save()
        rows = self.rows()
        if not rows:
            QMessageBox.information(self, "안내", "곡을 선택하세요.")
            return
        overwrite = self.ask_overwrite("자막")
        rows = [r for r in rows if overwrite or not self.items[r]["lyrics"]]
        if not rows:
            QMessageBox.information(self, "안내", "자막이 없는 곡을 선택하세요.")
            return
        targets = [(r, self.items[r]) for r in rows]
        lrc = self.lrc.isChecked()
        sources = [x for x in self.settings.values()["lyric_sources"] if x in lyrics.AUTO]
        if not sources:
            names = ", ".join(lyrics.SOURCES[x] for x in lyrics.AUTO)
            QMessageBox.information(self, "안내", f"일괄 넣기는 설정에서 {names} 중 하나를 켜야 합니다.")
            return

        def work(w):
            done, missed = {}, []
            for r, item in targets:
                if w.isInterruptionRequested():
                    break
                name = os.path.basename(item["path"])
                w.progress.emit(name)
                try:
                    artist, title = online.guess(item)
                    hit = None
                    for source in sources:  # 앞 사이트에 없으면 다음 사이트
                        hits, failed = lyrics.search([source], artist=artist, title=title)
                        hit = online.best_match(item, hits)
                        if hit:
                            break
                    if not hit:
                        missed.append(name)
                        continue
                    core.write(item["path"], lyrics=hit.get("syncedLyrics") or hit.get("plainLyrics"),
                               lrc_file=lrc)
                    self.push(item["path"])
                    done[r] = core.read(item["path"])
                except Exception as e:
                    missed.append(f"{name} ({e})")
            return done, missed

        done, missed = self.run("자막 검색 중...", work, len(targets))
        for r, info in done.items():
            self.items[r] = info
            self.fill_row(r)
        self.show_selection()
        QMessageBox.information(
            self, "완료",
            f"{len(done)}곡에 자막을 넣었습니다. 실패 {len(missed)}곡\n" + "\n".join(missed[:15]))

    def closeEvent(self, event):
        if self.check_thread is not None and self.check_thread.isRunning():
            self.check_thread.wait(8000)   # 업데이트 확인이 끝날 때까지 (최대 8초)
        self.playback.stop()
        self.ask_save()
        kept = [c.cache for c in self.remotes if c.pending]
        if kept:
            QMessageBox.warning(self, "업로드 안 된 파일",
                                "NAS에 올리지 못한 수정본이 아래 폴더에 남아 있습니다.\n" + "\n".join(kept))
        for c in self.remotes:
            c.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Mp3Tagger")
    app.setWindowIcon(app_icon())
    style.apply(app, nas.load_settings().get("theme", "어둡게"))
    w = Main()
    w.show()
    sys.exit(app.exec())
