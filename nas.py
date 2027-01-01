"""설정 저장, NAS 로그인(SMB), 외부 접속(WebDAV)"""
import hashlib
import json
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlsplit

import requests

CONFIG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                      "Mp3Tagger", "settings.json")
SERVICE = "Mp3Tagger"
DEFAULTS = {"mode": "smb", "nas": "", "domain": "", "port": 5006, "https": True,
            "folder": "", "user": "", "remember": False, "theme": "어둡게",
            "art_source": "itunes", "art_country": "KR", "art_size": 600,
            "art_overwrite": False, "korea_added": False, "world_added": False,
            "kr_tags_added": False,
            "lyric_sources": ["bugs", "genie", "melon", "lrclib", "netease", "ytmusic",
                              "musixmatch", "megalobiz", "genius"],
            "tag_sources": ["itunes", "spotify", "ytmusic", "bugs", "genie", "melon"],
            "spotify_client_id": "", "spotify_client_secret": "",
            "panel_order": ["cover", "tags", "lyrics"],   # 오른쪽 패널 블록 순서
            "panel_split": [300, 260, 230],               # 블록 높이 (픽셀)
            "update_auto": True,                          # 실행할 때 업데이트 자동 확인
            "update_skip": ""}                            # [다음에]로 건너뛴 버전 알림


# ---------- 설정 ----------
def load_settings():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            saved = {**DEFAULTS, **json.load(f)}
        if not saved.get("korea_added"):
            saved["lyric_sources"] = list(dict.fromkeys(["bugs", "genie"] + saved["lyric_sources"]))
        if not saved.get("world_added"):  # 예전에 저장한 설정에 멜론·유튜브뮤직 자막 추가
            saved["lyric_sources"] = list(dict.fromkeys(saved["lyric_sources"] + ["melon", "ytmusic"]))
        if not saved.get("kr_tags_added"):  # 예전에 저장한 설정에 국내 태그 검색 사이트 추가
            saved["tag_sources"] = list(dict.fromkeys(saved["tag_sources"] + ["bugs", "genie", "melon"]))
        return saved
    except (OSError, ValueError):
        return dict(DEFAULTS)


def load_password(user):
    try:
        import keyring
        return keyring.get_password(SERVICE, user) or ""
    except Exception:
        return ""


def _dump(s):
    """설정을 파일에 쓴다 (DEFAULTS에 있는 키만 저장된다)"""
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump({k: s.get(k, v) for k, v in DEFAULTS.items()}, f,
                  ensure_ascii=False, indent=2)


def save_settings(s, password):
    """비밀번호는 설정 파일이 아니라 윈도우 자격 증명 관리자에 저장"""
    _dump(s)
    if not s["user"]:
        return
    import keyring
    if s["remember"]:
        keyring.set_password(SERVICE, s["user"], password)
    elif keyring.get_password(SERVICE, s["user"]) is not None:
        keyring.delete_password(SERVICE, s["user"])


def set_setting(key, value):
    """설정 값 하나만 저장 (비밀번호는 그대로). 업데이트 막대의 [다음에] 기억 등에 쓴다"""
    s = load_settings()
    s[key] = value
    _dump(s)


def host_of(address):
    """주소창에 http:// 나 \\\\ 를 붙여 넣어도 호스트 이름만 사용"""
    a = address.strip().replace("\\", "/")
    if "://" in a:
        a = a.split("://", 1)[1]
    return a.strip("/").split("/")[0].split(":")[0]


# ---------- 집 안: 윈도우 공유폴더 ----------
def unc_path(s):
    host = host_of(s["nas"])
    folder = s["folder"].strip().replace("/", "\\").strip("\\")
    if not host or not folder:
        raise ValueError("NAS 주소와 폴더(공유폴더 이름)를 입력하세요.")
    return f"\\\\{host}\\{folder}"


def smb_login(s, password):
    path = unc_path(s)
    if os.name != "nt":
        raise RuntimeError("공유폴더 로그인은 윈도우에서만 됩니다.")
    import ctypes
    from ctypes import wintypes

    class NETRESOURCE(ctypes.Structure):
        _fields_ = [("dwScope", wintypes.DWORD), ("dwType", wintypes.DWORD),
                    ("dwDisplayType", wintypes.DWORD), ("dwUsage", wintypes.DWORD),
                    ("lpLocalName", wintypes.LPWSTR), ("lpRemoteName", wintypes.LPWSTR),
                    ("lpComment", wintypes.LPWSTR), ("lpProvider", wintypes.LPWSTR)]

    share = "\\".join(path.split("\\")[:4])  # \\호스트\공유폴더
    res = NETRESOURCE(dwType=1, lpRemoteName=share)
    code = ctypes.windll.mpr.WNetAddConnection2W(
        ctypes.byref(res), password or None, s["user"] or None, 0)
    if code == 1219:
        if os.path.isdir(path):  # 이미 다른 계정으로 연결되어 있고 접근 가능
            return path
        raise RuntimeError("같은 NAS에 다른 계정으로 이미 연결되어 있습니다. "
                           "윈도우에서 로그아웃하거나 재부팅 후 다시 시도하세요.")
    if code not in (0, 85):
        raise RuntimeError(f"로그인 실패: {ctypes.FormatError(code)} (오류 {code})")
    return path


# ---------- 외부: WebDAV ----------
class WebDav:
    def __init__(self, s, password):
        host = host_of(s["domain"] or s["nas"])
        if not host:
            raise ValueError("도메인 주소(또는 NAS 주소)를 입력하세요.")
        scheme = "https" if s["https"] else "http"
        self.base = f"{scheme}://{host}:{int(s['port'])}"
        self.session = requests.Session()
        self.session.auth = (s["user"].encode("utf-8"), password.encode("utf-8"))
        self.cache = tempfile.mkdtemp(prefix="mp3tagger_")
        self.files = {}      # 내 PC 임시파일 -> (원격 경로, 받을 때의 상태)
        self.pending = set()  # 업로드에 실패한 파일

    def url(self, path):
        return self.base + quote(path)

    def request(self, method, path, ok, **kw):
        # 응답 대기가 60초를 넘으면 실패로 본다: NAS 업로드가 멈춘 채
        # 작업 창이 몇 분씩 열려 있는 일이 없게 한다 (연결은 15초)
        kw.setdefault("timeout", (15, 60))
        r = self.session.request(method, self.url(path), allow_redirects=False, **kw)
        if r.status_code == 401:
            raise RuntimeError("로그인 실패: 아이디 또는 비밀번호를 확인하세요.")
        if r.status_code not in ok:
            raise RuntimeError(f"NAS 응답 오류 {r.status_code} ({method} {path})")
        return r

    def _propfind(self, path, depth):
        r = self.request("PROPFIND", path, (207,), headers={"Depth": str(depth)})
        out = []
        for node in ET.fromstring(r.content).findall("{DAV:}response"):
            href = unquote(urlsplit(node.findtext("{DAV:}href")).path)
            size = node.findtext(".//{DAV:}getcontentlength") or "0"
            mtime = node.findtext(".//{DAV:}getlastmodified") or ""
            is_dir = node.find(".//{DAV:}collection") is not None
            out.append((href, is_dir, (size, mtime)))
        return out

    def list(self, folder):
        """[(이름, 전체경로, 폴더여부, 상태)]"""
        folder = "/" + folder.strip("/")
        out = []
        for href, is_dir, sig in self._propfind(folder.rstrip("/") + "/", 1):
            path = href.rstrip("/")
            if path == folder.rstrip("/"):
                continue
            name = path.rsplit("/", 1)[-1]
            if not name.startswith((".", "@", "#recycle")):
                out.append((name, path, is_dir, sig))
        return sorted(out, key=lambda x: (not x[2], x[0].lower()))

    def _get(self, remote, local):
        with self.request("GET", remote, (200,), stream=True) as r, open(local + ".part", "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
        os.replace(local + ".part", local)

    def download(self, remote, sig, lrc=None):
        folder, name = remote.rsplit("/", 1)
        sub = os.path.join(self.cache, hashlib.sha1(folder.encode()).hexdigest()[:10])
        os.makedirs(sub, exist_ok=True)
        # 윈도우에서 쓸 수 없는 문자는 바꿔서 임시 저장
        safe = "".join("_" if c in '<>:"\\|?*' else c for c in name)
        local = os.path.join(sub, safe)
        if local in self.pending:
            return local  # 아직 못 올린 수정본은 덮어쓰지 않음
        self._get(remote, local)
        side = os.path.splitext(local)[0] + ".lrc"
        if lrc:
            self._get(lrc, side)
        elif os.path.exists(side):
            os.remove(side)
        self.files[local] = (remote, sig)
        return local

    def _put(self, local, remote):
        """임시 이름으로 올린 뒤 바꿔치기 (전송이 끊겨도 원본 보존)"""
        temp = remote + ".uploading"
        with open(local, "rb") as f:
            self.request("PUT", temp, (200, 201, 204), data=f)
        self.request("MOVE", temp, (201, 204),
                     headers={"Destination": self.url(remote), "Overwrite": "T"})

    def rename(self, old, new):
        """받아 둔 임시 파일의 이름이 바뀌면 추적 정보도 따라 옮긴다"""
        if old in self.files:
            self.files[new] = self.files.pop(old)
        if old in self.pending:
            self.pending.discard(old)
            self.pending.add(new)

    def push(self, local):
        """저장한 파일을 NAS에 반영. 로컬 파일이면 아무것도 하지 않음"""
        if local not in self.files:
            return
        remote, sig = self.files[local]
        self.pending.add(local)
        current = self._propfind(remote, 0)[0][2]
        if current != sig:
            raise RuntimeError("받은 뒤에 NAS의 원본이 바뀌었습니다. 다시 가져온 후 수정하세요.")
        self._put(local, remote)
        self.files[local] = (remote, self._propfind(remote, 0)[0][2])
        side = os.path.splitext(local)[0] + ".lrc"
        remote_side = remote.rsplit(".", 1)[0] + ".lrc"
        if os.path.exists(side):
            self._put(side, remote_side)
        elif os.path.exists(side + ".bak"):
            self.request("MOVE", remote_side, (201, 204, 404),
                         headers={"Destination": self.url(remote_side + ".bak"), "Overwrite": "T"})
            os.remove(side + ".bak")
        self.pending.discard(local)

    def close(self):
        if not self.pending:
            shutil.rmtree(self.cache, ignore_errors=True)
