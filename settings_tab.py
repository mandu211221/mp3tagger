import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget)

import core
import lyrics
import nas
import online
import style


class RemoteBrowser(QDialog):
    """WebDAV 폴더를 둘러보고 가져올 곡을 고르는 창"""

    def __init__(self, main, client, folder):
        super().__init__(main)
        self.main, self.client = main, client
        self.folder, self.entries, self.chosen = "/", [], []
        self.setWindowTitle("NAS에서 가져오기")
        self.resize(560, 520)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        self.where = QLabel()
        self.where.setObjectName("hint")
        box.addWidget(self.where)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.itemDoubleClicked.connect(self.enter)
        box.addWidget(self.list)
        row = QHBoxLayout()
        for text, fn in (("상위 폴더", self.up), ("전체 선택", self.list.selectAll),
                         ("선택한 곡 가져오기", self.pick), ("닫기", self.reject)):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        box.addLayout(row)
        self.ok = self.open(folder)

    def open(self, folder):
        folder = "/" + folder.strip("/")
        entries = self.main.run("폴더 읽는 중...", lambda w: self.client.list(folder))
        if entries is None:
            return False
        self.folder, self.entries = folder, entries
        self.where.setText(f"위치: {folder}   (폴더는 더블클릭)")
        self.list.clear()
        for index, (name, _, is_dir, _sig) in enumerate(entries):
            if is_dir or core.is_audio(name):
                item = QListWidgetItem(("[폴더] " if is_dir else "") + name)
                item.setData(Qt.UserRole, index)
                self.list.addItem(item)
        return True

    def enter(self, item):
        entry = self.entries[item.data(Qt.UserRole)]
        if entry[2]:
            self.open(entry[1])

    def up(self):
        self.open(self.folder.rsplit("/", 1)[0])

    def pick(self):
        picked = [self.entries[i.data(Qt.UserRole)] for i in self.list.selectedItems()]
        lrcs = {e[1].lower(): e[1] for e in self.entries if e[1].lower().endswith(".lrc")}
        self.chosen = [(e[1], e[3], lrcs.get(e[1].rsplit(".", 1)[0].lower() + ".lrc"))
                       for e in picked if not e[2]]
        if self.chosen:
            self.accept()


class SettingsTab(QScrollArea):
    """설정은 길어질 수 있으므로 스크롤로 감싼다 (탭이 창을 밀어 올리지 않게)"""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        page = QWidget()
        self.setWidget(page)
        s = nas.load_settings()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        group = QGroupBox("화면")
        screen = QFormLayout(group)
        screen.setSpacing(8)
        self.theme = QComboBox()
        for name in style.THEMES:
            self.theme.addItem(name, name)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.get("theme", "어둡게"))))
        self.theme.currentTextChanged.connect(self.apply_theme)
        theme_note = QLabel("밝게·어둡게 중 고르면 바로 반영되고, [설정 저장]을 눌러야 다음에도 유지됩니다.")
        theme_note.setObjectName("hint")
        theme_note.setWordWrap(True)
        screen.addRow("테마", self.theme)
        screen.addRow("", theme_note)
        outer.addWidget(group)

        group = QGroupBox("프로그램 업데이트")
        upd = QFormLayout(group)
        upd.setSpacing(8)
        self.update_auto = QCheckBox("실행할 때 새 버전 자동으로 확인")
        self.update_auto.setChecked(bool(s.get("update_auto", True)))
        self.update_auto.setToolTip(
            "깃허브 릴리스에서 새 버전을 찾아 창 위에 알려줍니다.\n"
            "[다음에]를 누른 버전은 다시 알리지 않습니다.\n"
            "인터넷이 안 되면 아무것도 없이 넘어갑니다.")
        upd.addRow(self.update_auto)
        outer.addWidget(group)

        group = QGroupBox("NAS 접속")
        form = QFormLayout(group)
        form.setSpacing(8)
        self.mode = QComboBox()
        self.mode.addItem("집 안: NAS 주소로 공유폴더 접속 (SMB)", "smb")
        self.mode.addItem("외부: 도메인 + 포트로 접속 (WebDAV)", "webdav")
        self.mode.setCurrentIndex(max(0, self.mode.findData(s["mode"])))
        self.nas = QLineEdit(s["nas"], placeholderText="예) 192.168.0.10")
        self.domain = QLineEdit(s["domain"], placeholderText="예) mynas.synology.me")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(s["port"]))
        self.https = QCheckBox("HTTPS 사용 (권장)")
        self.https.setChecked(s["https"])
        self.folder = QLineEdit(s["folder"], placeholderText="예) music 또는 music/가요")
        self.user = QLineEdit(s["user"])
        self.password = QLineEdit(nas.load_password(s["user"]) if s["remember"] else "")
        self.password.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("비밀번호 저장 (윈도우 자격 증명 관리자)")
        self.remember.setChecked(s["remember"])
        for label, widget in (("접속 방식", self.mode), ("NAS 주소", self.nas),
                              ("도메인 주소", self.domain), ("포트 번호", self.port),
                              ("", self.https), ("폴더", self.folder),
                              ("아이디", self.user), ("비밀번호", self.password),
                              ("", self.remember)):
            form.addRow(label, widget)
        outer.addWidget(group)

        group = QGroupBox("곡 태그 검색 사이트")
        tags = QFormLayout(group)
        tags.setSpacing(8)
        checks = QGridLayout()
        checks.setHorizontalSpacing(14)
        checks.setVerticalSpacing(6)
        self.tag_checks = {}
        for index, (key, name) in enumerate(online.TAG_SOURCES.items()):
            check = QCheckBox(name)
            check.setChecked(key in s["tag_sources"])
            self.tag_checks[key] = check
            checks.addWidget(check, index // 3, index % 3)
        tags.addRow(checks)
        self.spotify_id = QLineEdit(s["spotify_client_id"],
                                    placeholderText="Client ID")
        self.spotify_secret = QLineEdit(s["spotify_client_secret"],
                                        placeholderText="Client Secret")
        self.spotify_secret.setEchoMode(QLineEdit.Password)
        tags.addRow("스포티파이 Client ID", self.spotify_id)
        tags.addRow("스포티파이 Client Secret", self.spotify_secret)
        note = QLabel("스포티파이는 developer.spotify.com 에서 앱을 만든 뒤\n"
                      "위 두 값을 입력해야 검색할 수 있습니다. (없으면 스포티파이는 건너뜀)")
        note.setObjectName("hint")
        note.setWordWrap(True)
        tags.addRow(note)
        outer.addWidget(group)

        group = QGroupBox("앨범아트 온라인 검색")
        art = QFormLayout(group)
        art.setSpacing(8)

        def combo(choices, current):
            box = QComboBox()
            for text, value in choices:
                box.addItem(text, value)
            box.setCurrentIndex(max(0, box.findData(current)))
            return box

        self.art_source = combo((("iTunes", "itunes"), ("Deezer", "deezer"),
                                 ("벅스", "bugs"), ("지니", "genie"), ("멜론", "melon"),
                                 ("스포티파이", "spotify"), ("유튜브뮤직", "ytmusic")),
                                s["art_source"])
        self.art_country = combo((("한국", "KR"), ("미국", "US"), ("일본", "JP")), s["art_country"])
        self.art_size = combo((("600 x 600", 600), ("1000 x 1000", 1000), ("1400 x 1400", 1400)),
                              s["art_size"])
        self.art_overwrite = bool(s.get("art_overwrite", False))  # 예전 설정 값 호환용 (이제는 일괄 때 직접 물어봄)
        art.addRow("검색 사이트", self.art_source)
        art.addRow("검색 국가 (iTunes)", self.art_country)
        art.addRow("이미지 크기", self.art_size)
        outer.addWidget(group)

        group = QGroupBox("자막 검색 사이트")
        checks = QHBoxLayout(group)
        checks.setSpacing(14)
        self.lyric_checks = {}
        for key, name in lyrics.SOURCES.items():
            check = QCheckBox(name)
            check.setChecked(key in s["lyric_sources"])
            self.lyric_checks[key] = check
            checks.addWidget(check)
        outer.addWidget(group)

        row = QHBoxLayout()
        for text, fn, primary in (("설정 저장", self.save, True),
                                  ("로그인하고 불러오기", self.connect_nas, False)):
            b = QPushButton(text)
            if primary:
                b.setProperty("primary", "true")
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        outer.addLayout(row)
        note = QLabel("포트 번호와 HTTPS는 외부 접속(WebDAV)에만 적용됩니다.\n"
                      "시놀로지는 'WebDAV Server' 패키지를 설치해야 하며 기본 HTTPS 포트는 5006입니다.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        outer.addWidget(note)
        outer.addStretch()

    def apply_theme(self, name):
        """테마를 고르면 창을 다시 그리지 않고 바로 바꿔친다"""
        app = QApplication.instance()
        if app:
            style.apply(app, name)

    def values(self):
        d = {"mode": self.mode.currentData(), "nas": self.nas.text().strip(),
             "domain": self.domain.text().strip(), "port": self.port.value(),
             "https": self.https.isChecked(), "folder": self.folder.text().strip(),
             "user": self.user.text().strip(), "remember": self.remember.isChecked(),
             "theme": self.theme.currentData(),
             "update_auto": self.update_auto.isChecked(),
             "tag_sources": [k for k, c in self.tag_checks.items() if c.isChecked()],
             "spotify_client_id": self.spotify_id.text().strip(),
             "spotify_client_secret": self.spotify_secret.text().strip(),
             "art_source": self.art_source.currentData(),
             "art_country": self.art_country.currentData(),
             "art_size": self.art_size.currentData(),
             "art_overwrite": self.art_overwrite,
             "lyric_sources": [k for k, c in self.lyric_checks.items() if c.isChecked()],
             "korea_added": True, "world_added": True, "kr_tags_added": True}
        main = getattr(self, "main", None)
        if main is not None and hasattr(main, "panel_state"):
            d.update(main.panel_state())   # 패널 블록 순서·높이도 같이 저장
        return d

    def save(self, quiet=False):
        try:
            nas.save_settings(self.values(), self.password.text())
        except Exception as e:
            QMessageBox.warning(self, "설정 저장 실패", str(e))
            return
        if not quiet:
            QMessageBox.information(self, "설정", "저장했습니다.")

    def connect_nas(self):
        s, password = self.values(), self.password.text()
        self.save(quiet=True)
        try:
            if s["mode"] == "smb":
                path = self.main.run("로그인 중...", lambda w: nas.smb_login(s, password))
                if path:
                    self.main.tabs.setCurrentIndex(0)
                    self.main.path.setText(path)
                    self.main.load_folder(path)
                return
            if not s["https"] and QMessageBox.question(
                    self, "주의", "HTTPS를 끄면 비밀번호가 암호화되지 않고 전송됩니다. 계속할까요?"
                    ) != QMessageBox.Yes:
                return
            self.main.open_remote(nas.WebDav(s, password), s["folder"])
        except Exception as e:
            QMessageBox.warning(self, "접속 실패", str(e))
