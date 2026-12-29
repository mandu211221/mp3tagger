"""오른쪽 패널의 재생·자막 - 앨범아트 옆 탭으로 묶음

PlaybackCard: 재생·일시정지와 위치 조절(±0.5초), 자막 줄부터 재생, 다음 줄 재생,
자막 줄에 시간 찍기(동기화 자막 만들 때 씀). 재생 중에는 재생 위치에 맞는 자막 줄을
보여준다.
LyricList: 자막 탭의 줄 목록. 줄을 고르면(클릭·화살표) 그 시간부터 재생하고,
재생 위치의 줄을 하이라이트한다.
"""
import bisect
import os
import time

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QTextCursor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

import core

NO_TRACK = "곡을 선택하면 이 쪽에서 재생할 수 있습니다"


def _replace_ready(path):
    """Windows 에서 지금 이 파일의 이름을 바꿀 수 있는지(다른 핸들이 삭제를 막고 있지 않은지)"""
    if os.name != "nt" or not os.path.exists(path):
        return True
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                wintypes.HANDLE)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    DELETE, SHARE_ALL, OPEN_EXISTING = 0x00010000, 0x1 | 0x2 | 0x4, 3
    handle = k32.CreateFileW(path, DELETE, SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        return False
    k32.CloseHandle(handle)
    return True
IDLE = "재생을 누르면 지금 자막 줄이 이 쪽에 표시됩니다 ([00:12.34] 형식일 때)"


def mmss(sec):
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def timed_lines(text):
    """자막 입력창의 줄번호에 맞춘 [(줄번호, 본문, ms)] - 시간 표시가 있는 줄만, 시간순"""
    out = []
    for no, line in enumerate(text.splitlines()):
        for m, s, frac in core.TIME_RE.findall(line):
            ms = int(m) * 60000 + int(s) * 1000 + int((frac or "0").ljust(3, "0"))
            out.append((no, core.TIME_RE.sub("", line).strip(), ms))
    return sorted(out, key=lambda x: x[2])


class PlaybackCard(QWidget):
    """재생 조작과 지금 자막 줄 표시. 곡·자막은 메인 창에서 읽어 온다"""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.path = ""
        self.pairs = []   # [(줄번호, 본문, ms)] 시간순
        self.times = []
        self._line = -1
        self.on_line = None   # 자막 목록이 걸다: 재생 중 현재 줄 인덱스로 호출됨

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(7)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.play = QPushButton("▶  재생")
        self.play.setProperty("primary", "true")
        self.play.setEnabled(False)
        self.play.clicked.connect(self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.time = QLabel("0:00 / 0:00")
        self.time.setObjectName("coverCaption")
        row.addWidget(self.play)
        row.addWidget(self.slider, 1)
        row.addWidget(self.time)
        box.addLayout(row)

        grid = QGridLayout()          # 앨범아트 옆에서 좁은 탭이므로 2×2로 묶음
        grid.setSpacing(6)
        self.from_line = self.mini("선택 줄부터", self.play_from_cursor,
                                   "자막 입력창에서 커서를 놓은 줄의 시간부터 재생합니다")
        self.back = self.mini("◀ 0.5초", lambda: self.shift(-500),
                              "재생 위치를 0.5초 뒤로 옮깁니다")
        self.fwd = self.mini("0.5초 ▶", lambda: self.shift(500),
                             "재생 위치를 0.5초 앞으로 옮깁니다")
        self.stamp = self.mini("시간 찍기", self.stamp_time,
                               "자막 입력창의 커서 줄에 지금 재생 시각을 [00:00.00] 형태로 기록합니다")
        self.next_line = self.mini("다음 줄 재생", self.play_next_line,
                                   "자막 탭에서 고른 줄(또는 지금 재생 중인 줄)의 다음 줄부터 재생합니다")
        grid.addWidget(self.from_line, 0, 0)
        grid.addWidget(self.back, 0, 1)
        grid.addWidget(self.fwd, 1, 0)
        grid.addWidget(self.stamp, 1, 1)
        grid.addWidget(self.next_line, 2, 0, 1, 2)   # 재생 조작 아래에 폭 가득
        box.addLayout(grid)

        self.now = QLabel(IDLE)
        self.now.setObjectName("hint")
        box.addWidget(self.now)

        self.audio = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.durationChanged.connect(self.set_duration)
        self.player.positionChanged.connect(self.move_cursor)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.errorOccurred.connect(self.play_error)
        self.slider.sliderMoved.connect(self.player.setPosition)

    def mini(self, text, fn, tip):
        b = QPushButton(text)
        b.setObjectName("mini")
        b.setToolTip(tip)
        b.setEnabled(False)
        b.clicked.connect(lambda _=False: fn())
        return b

    # ---- 곡 준비 ----
    def set_track(self, path):
        """곡을 고를 때마다 호출: 이전 곡을 정지하고 새 곡을 준비한다 (자동 재생은 하지 않음)"""
        self.stop()
        self.path = path or ""
        self.pairs, self.times, self._line = [], [], -1
        for b in (self.play, self.from_line, self.back, self.fwd, self.stamp,
                  self.next_line):
            b.setEnabled(bool(self.path))
        if self.path:
            self.player.setSource(QUrl.fromLocalFile(self.path))
            self.show_now(IDLE)
        else:
            self.show_now(NO_TRACK)

    def stop(self):
        self.player.stop()
        self.player.setSource(QUrl())
        self.slider.setRange(0, 0)
        self.slider.setValue(0)
        self.update_time()

    def release(self):
        """지금 곡 파일에 대한 잠금을 놓는다 (이름 바꾸기·삭제 전에 호출).
        Windows 는 플레이어가 파일을 잡고 있으면 이름을 바꾸거나 지우지 못한다.
        놓은 뒤에는 파일을 다시 열지 않으므로, 곡을 이어 쓰려면 set_track(경로)을
        다시 불러야 한다. path 는 그대로 두어 호출한 쪽이 새 경로로 바꿀 수 있게 한다.
        플레이어(FFmpeg 백엔드)가 파일을 놓는 데 다음 이벤트 처리 한 번쯤 걸리므로,
        실제로 놓일 때까지 잠깐 기다린다."""
        if not self.path:
            return False
        path = self.path
        self.stop()
        deadline = time.monotonic() + 1.0
        while not _replace_ready(path) and time.monotonic() < deadline:
            QApplication.processEvents()
            time.sleep(0.02)
        return True

    # ---- 재생 조작 ----
    def toggle(self):
        if not self.path:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            # 저장 전의 입력창 자막을 그대로 적용한다 (줄 하이라이트도 매번 최신 내용으로)
            self.pairs = timed_lines(self.main.lyrics.toPlainText())
            self.times = [ms for _no, _body, ms in self.pairs]
            self._line = -1
            self.player.play()

    def play_now(self):
        """표에서 곡 줄을 더블클릭할 때 호출: 지금 재생 중이 아니라면 이 곡을 재생한다"""
        if not self.path:
            return
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            self.toggle()

    def shift(self, delta):
        if not self.path:
            return
        pos = max(self.player.position() + delta, 0)
        if self.player.duration():
            pos = min(pos, self.player.duration())
        self.player.setPosition(pos)

    def play_from_cursor(self):
        """자막 입력창에서 커서가 놓인 줄의 시간부터 재생한다"""
        if not self.path:
            return
        pairs = timed_lines(self.main.lyrics.toPlainText())
        if not pairs:
            self.show_now("시간 표시가 있는 줄이 없어 줄부터 재생할 수 없습니다. [00:12.34] 형식이 필요해요")
            return
        no = self.main.lyrics.textCursor().blockNumber()
        target = next((ms for line_no, _body, ms in pairs if line_no >= no), pairs[0][2])
        self.pairs, self._line = pairs, -1
        self.times = [ms for _no, _body, ms in pairs]
        self.player.setPosition(target)
        self.player.play()

    def play_from_ms(self, ms):
        """자막 탭에서 줄을 누르면 그 시간부터 재생한다"""
        if not self.path:
            self.show_now(NO_TRACK)
            return
        pairs = timed_lines(self.main.lyrics.toPlainText())
        if not pairs:
            self.show_now("시간 표시가 있는 줄이 없어 줄부터 재생할 수 없습니다. [00:12.34] 형식이 필요해요")
            return
        self.pairs, self._line = pairs, -1
        self.times = [ms for _no, _body, ms in pairs]
        self.player.setPosition(max(0, int(ms)))
        self.player.play()

    def play_next_line(self):
        """자막 탭에서 고른 줄(또는 지금 재생 중인 줄)의 다음 줄부터 재생한다"""
        if not self.path:
            self.show_now(NO_TRACK)
            return
        pairs = timed_lines(self.main.lyrics.toPlainText())
        if not pairs:
            self.show_now("시간 표시가 있는 줄이 없어 줄부터 재생할 수 없습니다. [00:12.34] 형식이 필요해요")
            return
        row = self._anchor_row(pairs)
        if row + 1 >= len(pairs):
            self.show_now("다음 줄이 없습니다. 지금 줄이 마지막 줄이에요")
            return
        self.play_from_ms(pairs[row + 1][2])

    def _anchor_row(self, pairs):
        """'다음 줄'의 기준 줄 인덱스: 자막 탭 선택 → 재생 중 줄 → 재생 위치 순으로 본다"""
        lyric_list = getattr(self.main, "lyric_list", None)
        row = lyric_list.currentRow() if lyric_list is not None else -1
        if 0 <= row < len(pairs):
            return row
        if 0 <= self._line < len(pairs):
            return self._line
        return bisect.bisect_right(self.times, self.player.position()) - 1

    def stamp_time(self):
        """커서 줄에 지금 재생 시각을 [00:00.00] 형태로 기록한다 (가사 동기화)"""
        if not self.path:
            return
        edit = self.main.lyrics
        lines = edit.toPlainText().splitlines()
        no = edit.textCursor().blockNumber()
        if no >= len(lines) or not lines[no].strip():
            self.show_now("시간 찍기는 내용이 있는 줄에 커서를 놓고 눌러야 합니다")
            return
        ms = self.player.position()
        line, done = lines[no], False

        def once(m):
            nonlocal done
            if done:
                return m.group(0)   # 시간 표시가 두 개면 첫 것만 바꾼다
            done = True
            return core.stamp(ms)

        new = core.TIME_RE.sub(once, line)
        if not done:
            new = core.stamp(ms) + " " + line.strip()
        cursor = edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                            QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(new)   # textChanged 는 변경 표시(self.mark)를 자동으로 부름
        cursor.setPosition(edit.textCursor().position())
        edit.setTextCursor(cursor)
        self.pairs = timed_lines(edit.toPlainText())
        self.times = [ms for _n, _b, ms in self.pairs]
        self._line = -1

    # ---- 플레이어 신호 ----
    def state_changed(self, state):
        self.play.setText("일시정지" if state == QMediaPlayer.PlayingState else "▶  재생")

    def set_duration(self, ms):
        self.slider.setRange(0, max(ms, 0))
        self.update_time()

    def move_cursor(self, ms):
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.update_time()
        if not self.pairs:
            return
        idx = max(bisect.bisect_right(self.times, ms) - 1, 0)
        if idx != self._line:
            self._line = idx
            self.show_now(self.pairs[idx][1], accent=True)
            if self.on_line:
                self.on_line(idx)   # 자막 탭 목록에서 지금 줄 하이라이트

    def update_time(self):
        self.time.setText(f"{mmss(self.player.position() // 1000)} / "
                          f"{mmss(self.player.duration() // 1000)}")

    def play_error(self, _error, message):
        self.play.setText("▶  재생")
        self.show_now(f"재생할 수 없습니다: {message}")

    def show_now(self, text, accent=False):
        """지금 자막 줄(인디고 굵게) 또는 안내 문구(회색)를 보여준다"""
        self.now.setObjectName("nowPlaying" if accent else "hint")
        self.now.setText(text)
        self.now.style().unpolish(self.now)
        self.now.style().polish(self.now)


class LyricList(QListWidget):
    """자막 탭의 줄 목록. 줄을 고르면(클릭·화살표) 그 시간부터 재생하고,
    재생 중에는 지금 재생 중인 줄을 선택로 보여준다"""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.pairs = []   # [(줄번호, 본문, ms)] 시간순
        self._sync = False   # 재생 하이라이트가 선택을 옮길 때 다시 재생하지 않게
        self.currentRowChanged.connect(self.on_current)

    def on_current(self, row):
        """고른 줄이 바뀌면 그 줄의 시간부터 재생한다"""
        if self._sync or row < 0:
            return
        item = self.item(row)
        ms = item.data(Qt.UserRole) if item is not None else None
        if ms is not None:
            self.main.playback.play_from_ms(ms)

    def refresh(self):
        """자막 입력창 내용을 다시 읽어 목록을 갱신한다"""
        self.pairs = timed_lines(self.main.lyrics.toPlainText())
        self.clear()
        if not self.pairs:
            item = QListWidgetItem("시간 표시가 있는 줄이 없습니다 ([00:12.34] 형식)")
            item.setData(Qt.UserRole, None)
            item.setFlags(Qt.NoItemFlags)   # 안내 항목은 클릭하지 않게
            self.addItem(item)
            return
        for _no, body, ms in self.pairs:
            item = QListWidgetItem(f"{mmss(ms // 1000)}  {body or '(내용 없음)'}")
            item.setData(Qt.UserRole, ms)
            item.setToolTip("이 줄의 시간부터 재생합니다")
            self.addItem(item)

    def highlight(self, idx):
        """재생 위치의 줄을 목록에서 선택해 보여준다 (스크롤도 따라간다)"""
        if not (0 <= idx < self.count()):
            return
        self._sync = True
        try:
            self.setCurrentRow(idx)
        finally:
            self._sync = False