"""앨범아트 검색 창 (썸네일 목록)"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

import online


class ArtPicker(QDialog):
    def __init__(self, main, query, options):
        super().__init__(main)
        self.main, self.options, self.hits = main, options, []
        self.setWindowTitle("인터넷 앨범아트 검색")
        self.resize(780, 560)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.query = QLineEdit(query)
        button = QPushButton("검색")
        button.setAutoDefault(False)
        button.clicked.connect(lambda _=False: self.search())
        self.query.returnPressed.connect(self.search)
        row.addWidget(self.query)
        row.addWidget(button)
        box.addLayout(row)
        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setMovement(QListView.Static)
        self.list.setIconSize(QSize(150, 150))
        self.list.setGridSize(QSize(180, 210))
        self.list.setWordWrap(True)
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        box.addWidget(self.list)
        self.status = QLabel()
        self.status.setObjectName("hint")
        box.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        for b in buttons.buttons():
            b.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.search()

    def search(self):
        text = self.query.text().strip()

        def work(w):
            found, seen = [], set()
            for hit in online.search_art(text, **self.options):
                if w.isInterruptionRequested():
                    break
                if hit["art"] in seen:
                    continue
                seen.add(hit["art"])
                w.progress.emit(f"미리보기 받는 중 ({len(found) + 1})")
                try:
                    found.append((hit, online.download(hit["thumb"])))
                except Exception:
                    pass
            return found

        result = self.main.run("앨범아트 검색 중...", work) or []
        self.list.clear()
        self.hits = [hit for hit, _ in result]
        for hit, data in result:
            pixmap = QPixmap()
            pixmap.loadFromData(data)
            item = QListWidgetItem(QIcon(pixmap), f"{hit['album']}\n{hit['artist']}")
            item.setTextAlignment(Qt.AlignHCenter)
            item.setToolTip(f"{hit['album']} - {hit['artist']}")
            self.list.addItem(item)
        if self.hits:
            self.list.setCurrentRow(0)
        self.status.setText(f"{len(self.hits)}건" if self.hits else "결과 없음. 검색어를 바꿔 보세요.")

    def selected(self):
        if self.exec() and self.list.currentRow() >= 0:
            return self.hits[self.list.currentRow()]
        return None
