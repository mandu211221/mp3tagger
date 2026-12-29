"""중복 파일 찾기 창 - 현재 목록에서 같은 곡을 찾아 보고, 체크한 파일을 원본째 삭제한다

찾는 기준은 세 가지다.
  태그 : 제목·가수·앨범이 모두 같은 곡 (음질만 다른 재녹음 파일 찾기)
  해시 : 파일 내용이 바이트까지 같은 곡 (같은 파일을 두 폴더에 복사한 경우)
  크기 : 파일 크기가 같은 곡
"""
import hashlib
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

import core
from player import mmss

CRITERIA = (("tags", "태그 (제목·가수·앨범)"),
            ("hash", "파일 내용 (해시)"),
            ("size", "파일 크기"))


def size_text(n):
    if n >= 1 << 30:
        return f"{n / (1 << 30):.2f} GB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.1f} MB"
    return f"{max(n, 0) / 1024:.0f} KB"


def file_hash(path):
    """파일 내용 해시 (1MB씩 읽음)"""
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def group_key(item, criterion, cache=None):
    """한 곡의 비교 열쇠. 묶을 수 없는 곡(태그가 비었거나 읽을 수 없음)은 None"""
    path = item["path"]
    if criterion == "tags":
        title = item["title"].strip().casefold()
        artist = item["artist"].strip().casefold()
        album = item["album"].strip().casefold()
        if not title and not artist:
            return None   # 태그가 비어 있는 곡끼리 묶지 않는다
        return ("tags", title, artist, album)
    if criterion == "size":
        return ("size", os.path.getsize(path))
    if cache is None:
        cache = {}
    if path not in cache:
        cache[path] = file_hash(path)
    return ("hash", cache[path])


def group_duplicates(items, criterion, worker=None, cache=None):
    """같은 기준을 가진 곡끼리 묶어 2곡 이상인 그룹만 돌려준다.
    hash 기준은 cache[path]에 해시를 기억해 두었다가 다시 검색할 때 재사용한다.
    파일을 읽을 수 없는 곡은 건너뛴다."""
    groups = {}
    for n, item in enumerate(items, 1):
        if worker is not None:
            if worker.isInterruptionRequested():
                break
            worker.progress.emit(f"({n}/{len(items)}) {os.path.basename(item['path'])}")
        try:
            key = group_key(item, criterion, cache)
        except OSError:
            continue
        if key is not None:
            groups.setdefault(key, []).append(item)
    return [g for g in groups.values() if len(g) > 1]


class DuplicateDialog(QDialog):
    """현재 목록에서 중복을 찾아 표로 보여주고, 체크한 파일을 삭제(원본째)하는 창"""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.hasher = {}        # path → 해시 (다시 검색할 때 재사용)
        self.groups = []        # [[item, ...], ...]
        self.rows = []          # [(그룹번호, item)] - 표의 행 순서
        self.setWindowTitle("중복 파일 찾기")
        self.resize(980, 600)

        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("찾는 기준"))
        self.criterion = QComboBox()
        for key, label in CRITERIA:
            self.criterion.addItem(label, key)
        self.criterion.setToolTip("태그: 제목·가수·앨범이 모두 같은 곡\n"
                                  "파일 내용: 바이트까지 똑같은 파일\n파일 크기: 크기만 같은 파일")
        top.addWidget(self.criterion)
        self.scan_btn = QPushButton("중복 검색")
        self.scan_btn.setAutoDefault(False)
        self.scan_btn.setProperty("primary", "true")
        self.scan_btn.clicked.connect(lambda _=False: self.scan())
        top.addWidget(self.scan_btn)
        top.addStretch(1)
        box.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["삭제", "그룹", "파일명", "경로", "크기", "길이"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 48)
        h.setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 48)
        h.setSectionResizeMode(2, QHeaderView.Interactive)
        self.table.setColumnWidth(2, 260)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        box.addWidget(self.table, 1)

        self.status = QLabel("검색을 누르면 현재 목록에서 중복을 찾습니다")
        self.status.setObjectName("hint")
        box.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.all_btn = QPushButton("모두 선택")
        self.none_btn = QPushButton("선택 해제")
        self.del_btn = QPushButton("선택한 파일 삭제")
        close_btn = QPushButton("닫기")
        for b in (self.all_btn, self.none_btn, self.del_btn, close_btn):
            b.setAutoDefault(False)
        self.all_btn.clicked.connect(lambda _=False: self.check_all(True))
        self.none_btn.clicked.connect(lambda _=False: self.check_all(False))
        self.del_btn.clicked.connect(lambda _=False: self.delete_checked())
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(self.all_btn)
        buttons.addWidget(self.none_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.del_btn)
        buttons.addWidget(close_btn)
        box.addLayout(buttons)

    def scan(self):
        """고른 기준으로 현재 목록(self.main.items)을 다시 훑는다"""
        items = list(self.main.items)
        if not items:
            self.status.setText("목록에 곡이 없습니다. 먼저 폴더나 파일을 불러오세요.")
            return
        kind = self.criterion.currentData()
        groups = self.main.run("중복 찾는 중...",
                               lambda w: group_duplicates(items, kind, w, self.hasher),
                               len(items))
        if groups is None:
            return
        self.fill(groups)

    def fill(self, groups):
        self.groups = groups
        self.rows = [(gi, item) for gi, group in enumerate(groups, 1) for item in group]
        self.table.setRowCount(len(self.rows))
        for r, (gi, item) in enumerate(self.rows):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Unchecked)
            self.table.setItem(r, 0, check)
            path = item["path"]
            try:
                size = size_text(os.path.getsize(path))
            except OSError:
                size = "?"
            cells = (str(gi), os.path.basename(path), os.path.dirname(path) or ".", size,
                     mmss(item["duration"]))
            for col, text in enumerate(cells, 1):
                cell = QTableWidgetItem(text)
                cell.setToolTip(path)
                self.table.setItem(r, col, cell)
        if groups:
            self.status.setText(f"중복 {len(groups)}그룹 · 파일 {len(self.rows)}개 — "
                                "삭제할 파일에 체크한 뒤 [선택한 파일 삭제]를 누르세요")
        else:
            self.status.setText("중복 파일이 없습니다")

    def check_all(self, on):
        state = Qt.Checked if on else Qt.Unchecked
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item is not None:
                item.setCheckState(state)

    def checked_paths(self):
        rows = [r for r in range(self.table.rowCount())
                if self.table.item(r, 0) is not None
                and self.table.item(r, 0).checkState() == Qt.Checked]
        return [self.rows[r][1]["path"] for r in rows]

    def delete_checked(self):
        """체크한 파일을 확인 뒤 원본째 지우고, 목록에서도 뺀 뒤 결과를 다시 그린다"""
        paths = self.checked_paths()
        if not paths:
            self.status.setText("삭제할 파일에 먼저 체크하세요")
            return
        names = "\n".join(os.path.basename(p) for p in paths[:10])
        more = f"\n... 외 {len(paths) - 10}개" if len(paths) > 10 else ""
        if QMessageBox.question(
                self, "파일 삭제",
                f"체크한 {len(paths)}개 파일을 지울까요?\n"
                "원본 파일을 완전히 지웁니다 (휴지통으로 가지 않으며 되돌릴 수 없음).\n"
                "같은 이름의 .lrc 자막 파일도 함께 지웁니다.\n\n" + names + more,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.main.ask_save()           # 저장하지 않은 편집이 있으면 먼저 묻는다
        self.main.stop_playing(paths)  # 재생 중인 파일은 잠겨 있을 수 있으므로 멈춘다
        result = self.main.run("파일 삭제 중...",
                               lambda w: core.delete_files(paths, w), len(paths))
        if result is None:
            return
        gone, errors = result
        self.main.remove_items(gone)   # 메인 목록·표에서도 뺀다
        dead = {os.path.normcase(p) for p in gone}
        self.groups = [[it for it in g if os.path.normcase(it["path"]) not in dead]
                       for g in self.groups]
        self.fill([g for g in self.groups if len(g) > 1])
        if errors:
            QMessageBox.warning(self, "일부 삭제 실패", "\n".join(errors[:15]))
