"""자동 업데이트 확인: 깃허브 릴리스에서 새 버전을 찾아 창 위 알림 막대로 알려 준다

mandu211221/mp3tagger 의 최신 Releases 를 확인한다.
확인은 별도 스레드에서 돌므로 화면이 멈추지 않고, 인터넷이 안 되면 조용히 넘어간다.
"""
import re

import requests
from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

import nas

REPO = "mandu211221/mp3tagger"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
HEADERS = {"User-Agent": "mp3tagger", "Accept": "application/vnd.github+json"}
TIMEOUT = 6   # 초 — 이 안에 응답이 없으면 실패로 본다


def version_key(text):
    """'v2026.4' → (2026, 4). 숫자가 없으면 가장 오래된 버전으로 본다"""
    nums = re.findall(r"\d+", text or "")
    return tuple(int(x) for x in nums) if nums else (0,)


def is_newer(tag, current):
    """릴리스 태그가 현재 버전보다 최신이면 True"""
    return version_key(tag) > version_key(current)


def latest_release():
    """깃허브 최신 릴리스 정보. 실패하면 예외가된다"""
    r = requests.get(API_LATEST, headers=HEADERS, timeout=TIMEOUT)
    if r.status_code == 404:
        raise RuntimeError("깃허브에 등록된 릴리스가 아직 없습니다")
    r.raise_for_status()
    data = r.json()
    return {"tag": data.get("tag_name") or "",
            "url": data.get("html_url") or RELEASES_PAGE,
            "notes": (data.get("body") or "").strip(),
            "date": (data.get("published_at") or "")[:10]}


class CheckThread(QThread):
    """확인 작업은 별도 스레드에서 (화면이 멈추지 않게)"""
    done = Signal(object)   # 릴리스 정보(dict)
    fail = Signal(str)      # 실패한 이유

    def __init__(self, current, parent=None):
        super().__init__(parent)
        self.current = current

    def run(self):
        try:
            info = latest_release()
        except Exception as e:
            self.fail.emit(str(e))
            return
        info["newer"] = is_newer(info["tag"], self.current)
        self.done.emit(info)


class UpdateBanner(QFrame):
    """새 버전이 있을 때 탭 위에 뜨는 알림 막대"""

    def __init__(self, parent, current):
        super().__init__(parent)
        self.current = current
        self.info = None
        self.setObjectName("updateBanner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 6)
        lay.setSpacing(8)
        self.text = QLabel()
        self.text.setObjectName("updateBannerText")
        self.text.setWordWrap(True)
        lay.addWidget(self.text, 1)
        open_btn = QPushButton("다운로드 페이지 열기")
        open_btn.setProperty("primary", "true")
        open_btn.setToolTip("웹 브라우저로 깃허브 릴리스 페이지를 엽니다")
        open_btn.clicked.connect(lambda _=False: self.open_page())
        later_btn = QPushButton("다음에")
        later_btn.setToolTip("이 버전은 다시 알리지 않습니다.\n더 최신 버전이 나오면 다시 알립니다")
        later_btn.clicked.connect(lambda _=False: self.later())
        close_btn = QPushButton("✕")
        close_btn.setObjectName("mini")
        close_btn.setToolTip("가립니다 (다음에 켤 때는 다시 확인합니다)")
        close_btn.clicked.connect(lambda _=False: self.hide())
        lay.addWidget(open_btn)
        lay.addWidget(later_btn)
        lay.addWidget(close_btn)
        self.hide()   # 새 버전이 확인될 때까지 숨긴다

    def show_update(self, info):
        self.info = info
        when = f" · {info['date']} 배포" if info.get("date") else ""
        self.text.setText(f"새 버전 {info['tag']}이(가) 있습니다 (현재 {self.current}){when}")
        self.show()

    def open_page(self):
        if self.info:
            QDesktopServices.openUrl(QUrl(self.info["url"]))

    def later(self):
        """이 버전은 '다음에': 설정에 기억해 두고 다음부터 알리지 않는다"""
        if self.info:
            nas.set_setting("update_skip", self.info["tag"])
        self.hide()
