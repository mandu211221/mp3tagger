"""음악 파일 태그·가사 읽기/쓰기 (로컬 경로와 \\\\NAS\\공유폴더 경로 모두 사용 가능)

형식마다 태그 저장 방식이 달라서 4가지로 나눠 처리한다.
  ID3    : mp3, wav, aiff, dsf
  Vorbis : flac, ogg, opus
  MP4    : m4a, m4b, mp4
  ASF    : wma
  APEv2  : ape, wv
"""
import base64
import os
import re
import struct
import time

import mutagen
from mutagen.apev2 import APEv2File, APEBinaryValue
from mutagen.asf import ASF, ASFByteArrayAttribute
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (ID3, APIC, SYLT, TALB, TCON, TDRC, TIT2, TPE1, TPE2,
                         TRCK, USLT, ID3NoHeaderError)
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover

EXTS = (".mp3", ".flac", ".m4a", ".m4b", ".mp4", ".ogg", ".opus", ".wav",
        ".aif", ".aiff", ".wma", ".ape", ".wv", ".dsf")
FIELDS = ("title", "artist", "album", "albumartist", "date", "track", "genre")
ID3_KEYS = dict(zip(FIELDS, (TIT2, TPE1, TALB, TPE2, TDRC, TRCK, TCON)))
VORBIS_KEYS = dict(zip(FIELDS, ("title", "artist", "album", "albumartist", "date",
                                "tracknumber", "genre")))
MP4_KEYS = dict(zip(FIELDS, ("\xa9nam", "\xa9ART", "\xa9alb", "aART", "\xa9day",
                             "trkn", "\xa9gen")))
ASF_KEYS = dict(zip(FIELDS, ("Title", "Author", "WM/AlbumTitle", "WM/AlbumArtist",
                             "WM/Year", "WM/TrackNumber", "WM/Genre")))
APE_KEYS = dict(zip(FIELDS, ("Title", "Artist", "Album", "Album Artist", "Year",
                             "Track", "Genre")))
TIME_RE = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
# NAS 시스템 폴더(썸네일, 휴지통)
SKIP_DIRS = {"@eadir", "#recycle", "@recycle", "$recycle.bin", "#snapshot", "@recently-snapshot"}
# 파일 이름으로 쓸 수 없는 글자, 윈도우 예약 이름(CON, NUL 등)
INVALID_NAME_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
RESERVED_NAMES = {"con", "prn", "aux", "nul",
                  *(f"com{i}" for i in range(1, 10)),
                  *(f"lpt{i}" for i in range(1, 10))}


def is_audio(name):
    return name.lower().endswith(EXTS) and not name.startswith("._")


def scan(folder):
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(files):
            if is_audio(name):
                yield os.path.join(root, name)


def _mime(data):
    return "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"


class Id3Tags:
    def __init__(self, path):
        if path.lower().endswith(".mp3"):
            self.audio = None
            try:
                self.tags = ID3(path)
            except ID3NoHeaderError:
                self.tags = ID3()
            try:
                self.duration = MP3(path).info.length
            except Exception:
                self.duration = 0
        else:  # wav, aiff, dsf: 파일 안의 ID3 영역
            self.audio = _open(path)
            if self.audio.tags is None:
                self.audio.add_tags()
            self.tags, self.duration = self.audio.tags, self.audio.info.length
        self.path = path

    def get(self, key):
        f = self.tags.get(ID3_KEYS[key].__name__)
        return str(f.text[0]) if f and f.text else ""

    def set(self, key, value):
        frame = ID3_KEYS[key]
        self.tags.delall(frame.__name__)
        if value:
            self.tags.add(frame(encoding=1, text=[value]))

    def has_cover(self):
        return bool(self.tags.getall("APIC"))

    def cover(self):
        for f in self.tags.getall("APIC"):
            if f.data:
                return f.data
        return b""

    def set_cover(self, data):
        self.tags.delall("APIC")
        self.tags.add(APIC(encoding=1, mime=_mime(data), type=3, desc="", data=data))

    def lyrics(self):
        for f in self.tags.getall("USLT"):
            if f.text:
                return f.text
        for f in self.tags.getall("SYLT"):
            if f.format == 2 and f.text:
                return "\n".join(f"{stamp(ms)}{t.strip()}" for t, ms in f.text)
        return ""

    def set_lyrics(self, text):
        self.tags.delall("USLT")
        self.tags.delall("SYLT")
        if text:
            # 많은 플레이어가 USLT 안의 LRC 형식을 읽으므로 원문 그대로 저장
            self.tags.add(USLT(encoding=1, lang="kor", desc="", text=text))
            synced = parse_lrc(text)
            if synced:
                self.tags.add(SYLT(encoding=1, lang="kor", format=2, type=1, desc="", text=synced))

    def save(self):
        self.tags.update_to_v23()  # 차량·구형 기기 호환을 위해 ID3v2.3
        if self.audio is None:
            self.tags.save(self.path, v2_version=3)
        else:
            self.audio.save(v2_version=3)


class Tags:
    """MP3 계열 외 형식의 공통 부분"""

    def __init__(self, audio):
        if audio.tags is None:
            audio.add_tags()
        self.audio, self.tags, self.duration = audio, audio.tags, audio.info.length

    def save(self):
        self.audio.save()


class VorbisTags(Tags):
    def get(self, key):
        return (self.tags.get(VORBIS_KEYS[key]) or [""])[0]

    def set(self, key, value):
        name = VORBIS_KEYS[key]
        if value:
            self.tags[name] = [value]
        elif name in self.tags:
            del self.tags[name]

    def has_cover(self):
        if isinstance(self.audio, FLAC) and self.audio.pictures:
            return True
        return "metadata_block_picture" in self.tags

    def cover(self):
        if isinstance(self.audio, FLAC) and self.audio.pictures:
            return self.audio.pictures[0].data or b""
        found = self.tags.get("metadata_block_picture")
        if found:
            try:
                return Picture(base64.b64decode(found[0])).data or b""
            except Exception:
                return b""
        return b""

    def set_cover(self, data):
        pic = Picture()
        pic.type, pic.mime, pic.data = 3, _mime(data), data
        if isinstance(self.audio, FLAC):
            self.audio.clear_pictures()
            self.audio.add_picture(pic)
        else:
            self.tags["metadata_block_picture"] = [base64.b64encode(pic.write()).decode("ascii")]

    def lyrics(self):
        found = self.tags.get("lyrics") or self.tags.get("unsyncedlyrics")
        return found[0] if found else ""

    def set_lyrics(self, text):
        for name in ("lyrics", "unsyncedlyrics"):
            if name in self.tags:
                del self.tags[name]
        if text:
            self.tags["lyrics"] = [text]


class Mp4Tags(Tags):
    def get(self, key):
        value = self.tags.get(MP4_KEYS[key])
        if not value:
            return ""
        if key == "track":
            number, total = value[0]
            return f"{number}/{total}" if total else str(number)
        return str(value[0])

    def set(self, key, value):
        name = MP4_KEYS[key]
        if key == "genre":
            self.tags.pop("gnre", None)
        if not value:
            self.tags.pop(name, None)
        elif key == "track":
            m = re.fullmatch(r"(\d+)(?:\s*/\s*(\d+))?", value)
            if not m:
                raise ValueError("트랙은 3 또는 3/12 형식으로 입력하세요.")
            self.tags[name] = [(int(m[1]), int(m[2] or 0))]
        else:
            self.tags[name] = [value]

    def has_cover(self):
        return bool(self.tags.get("covr"))

    def cover(self):
        found = self.tags.get("covr")
        return bytes(found[0]) if found else b""

    def set_cover(self, data):
        fmt = MP4Cover.FORMAT_PNG if _mime(data) == "image/png" else MP4Cover.FORMAT_JPEG
        self.tags["covr"] = [MP4Cover(data, imageformat=fmt)]

    def lyrics(self):
        return (self.tags.get("\xa9lyr") or [""])[0]

    def set_lyrics(self, text):
        if text:
            self.tags["\xa9lyr"] = [text]
        else:
            self.tags.pop("\xa9lyr", None)


class AsfTags(Tags):
    def _get(self, name):
        value = self.tags.get(name)
        return str(value[0]) if value else ""

    def _set(self, name, value):
        if value:
            self.tags[name] = [value]
        elif name in self.tags:
            del self.tags[name]

    def get(self, key):
        return self._get(ASF_KEYS[key])

    def set(self, key, value):
        self._set(ASF_KEYS[key], value)

    def has_cover(self):
        return "WM/Picture" in self.tags

    def cover(self):
        value = self.tags.get("WM/Picture")
        if not value:
            return b""
        raw = bytes(value[0])
        # [타입][길이][MIME\0][설명\0][이미지] 구조인데 타입 길이가 1바이트인지
        # 4바이트인지 알 수 없으므로 이미지 magic으로 시작 위치를 찾는다.
        pos = max(raw.find(b"\xff\xd8"), raw.find(b"\x89PNG"))
        return raw[pos:] if pos >= 0 else b""

    def set_cover(self, data):
        # 종류(3=앞표지), 크기, MIME, 설명, 이미지
        blob = (struct.pack("<BI", 3, len(data))
                + (_mime(data) + "\0").encode("utf-16-le") + "\0".encode("utf-16-le") + data)
        self.tags["WM/Picture"] = [ASFByteArrayAttribute(blob)]

    def lyrics(self):
        return self._get("WM/Lyrics")

    def set_lyrics(self, text):
        self._set("WM/Lyrics", text)


class ApeTags(Tags):
    def _set(self, name, value):
        if value:
            self.tags[name] = value
        elif name in self.tags:
            del self.tags[name]

    def get(self, key):
        return str(self.tags.get(APE_KEYS[key], ""))

    def set(self, key, value):
        self._set(APE_KEYS[key], value)

    def has_cover(self):
        return "Cover Art (Front)" in self.tags

    def cover(self):
        value = self.tags.get("Cover Art (Front)")
        if not value:
            return b""
        raw = bytes(value)
        # "cover.jpg\0" 같은 이름 뒤의 이미지 데이터만 반환한다.
        pos = max(raw.find(b"\xff\xd8"), raw.find(b"\x89PNG"))
        return raw[pos:] if pos >= 0 else b""

    def set_cover(self, data):
        ext = b"png" if _mime(data) == "image/png" else b"jpg"
        self.tags["Cover Art (Front)"] = APEBinaryValue(b"cover." + ext + b"\0" + data)

    def lyrics(self):
        return str(self.tags.get("Lyrics", ""))

    def set_lyrics(self, text):
        self._set("Lyrics", text)


def _open(path):
    audio = mutagen.File(path)
    if audio is None:
        raise ValueError("지원하지 않거나 손상된 파일입니다.")
    return audio


def _load(path):
    """확장자가 아니라 실제 내용으로 형식을 판별 (mp3, wav 등 ID3 계열 제외)"""
    if path.lower().endswith((".mp3", ".wav", ".aif", ".aiff", ".dsf")):
        return Id3Tags(path)
    audio = _open(path)
    if isinstance(audio, MP4):
        return Mp4Tags(audio)
    if isinstance(audio, ASF):
        return AsfTags(audio)
    if isinstance(audio, APEv2File):
        return ApeTags(audio)
    if isinstance(audio, FLAC) or type(audio).__name__.startswith("Ogg"):
        return VorbisTags(audio)
    raise ValueError("지원하지 않는 형식입니다.")


def lrc_path(path):
    return os.path.splitext(path)[0] + ".lrc"


def safe_name(text, limit=100):
    """파일 이름으로 쓸 수 없는 글자를 공백으로 바꾸고 끝의 점·공백을 지운다"""
    name = INVALID_NAME_RE.sub(" ", text)
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    return name[:limit].rstrip(" .")


def _replace_waiting(src, dst, tries=20, delay=0.05):
    """다른 프로그램(재생기 등)이 파일을 잠깐 잡고 있어 옮기지 못하면
    놓일 때까지 조금 기다렸다 다시 시도한다 (Windows PermissionError / WinError 32)"""
    for n in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if n == tries - 1:
                raise
            time.sleep(delay)


def rename_by_tags(path, artist="", title=""):
    """곡 파일을 '가수 - 제목.확장자'로 바꾼다 (트랙번호는 넣지 않는다).

    같은 이름이 있으면 ' (2)', ' (3)' …을 붙이고, 새 이름을 만들 수 없으면
    (가수·제목이 모두 비었거나 예약어이거나 이미 같은 이름) 그대로 둔다.
    같은 이름의 .lrc / .lrc.bak 자막 파일도 함께 바꾼다. 바뀐 경로를 돌려준다.
    """
    artist, title = (artist or "").strip(), (title or "").strip()
    if not artist and not title:
        return path
    stem = safe_name(f"{artist} - {title}" if artist and title else artist or title)
    if not stem or stem.casefold() in RESERVED_NAMES:
        return path
    folder, old_name = os.path.split(path)
    ext = os.path.splitext(old_name)[1]
    new = os.path.join(folder, stem + ext)
    n = 2
    while os.path.exists(new) and os.path.normcase(new) != os.path.normcase(path):
        new = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    if os.path.normcase(new) == os.path.normcase(path):
        return path   # 이미 같은 이름
    _replace_waiting(path, new)
    old_lrc, new_lrc = lrc_path(path), lrc_path(new)
    for old_side, new_side in ((old_lrc, new_lrc), (old_lrc + ".bak", new_lrc + ".bak")):
        if os.path.exists(old_side):
            try:
                os.replace(old_side, new_side)
            except OSError:
                pass
    return new


def delete_files(paths, progress=None):
    """음악 파일과 같은 이름의 자막(.lrc, .lrc.bak)을 지운다.
    같은 이름의 다른 형식 곡(노래.flac 등)이 남아 있으면 .lrc는 그 곡을 위해 남긴다.
    이미 없는 파일은 지운 것으로 친다. (지운 목록, 오류 목록)"""
    removed, errors = [], []
    for n, path in enumerate(paths, 1):
        if progress is not None and progress.isInterruptionRequested():
            break
        if progress is not None:
            progress.progress.emit(f"삭제 중 ({n}/{len(paths)}) {os.path.basename(path)}")
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as e:
            errors.append(f"{os.path.basename(path)}: {e}")
            continue
        stem = os.path.splitext(path)[0]
        shared = any(os.path.normcase(stem + e) != os.path.normcase(path)
                     and os.path.exists(stem + e) for e in EXTS)
        if not shared:
            for side in (lrc_path(path), lrc_path(path) + ".bak"):
                try:
                    os.remove(side)
                except OSError:
                    pass
        removed.append(path)
    return removed, errors


def read(path):
    tags = _load(path)
    info = {"path": path, "duration": tags.duration, "has_cover": tags.has_cover()}
    for key in FIELDS:
        info[key] = tags.get(key)
    info["lyrics"] = tags.lyrics().replace("\r\n", "\n") or _read_lrc(path)
    return info


def cover_data(path):
    """파일에 내장된 앨범 아트 바이트 (없으면 b"")"""
    try:
        return _load(path).cover()
    except Exception:
        return b""


def _read_lrc(path):
    if os.path.exists(lrc_path(path)):
        for enc in ("utf-8-sig", "cp949"):
            try:
                with open(lrc_path(path), encoding=enc) as fh:
                    return fh.read().strip()
            except UnicodeDecodeError:
                pass
    return ""


def stamp(ms):
    cs = int(round(ms / 10))
    return f"[{cs // 6000:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}]"


def parse_lrc(text):
    out = []
    for line in text.splitlines():
        body = TIME_RE.sub("", line).strip()
        for m, s, frac in TIME_RE.findall(line):
            ms = int(m) * 60000 + int(s) * 1000 + int((frac or "0").ljust(3, "0"))
            out.append((body, ms))
    return sorted(out, key=lambda x: x[1])


def write(path, fields=None, cover=None, lyrics=None, lrc_file=False):
    """fields에 들어 있는 항목만 변경. lyrics=None이면 가사는 그대로 둠."""
    tags = _load(path)
    for key, value in (fields or {}).items():
        tags.set(key, value.strip())
    if cover:
        tags.set_cover(cover)
    if lyrics is not None:
        lyrics = lyrics.strip()
        tags.set_lyrics(lyrics)
    tags.save()
    if lyrics is not None and lrc_file:
        if parse_lrc(lyrics):
            with open(lrc_path(path), "w", encoding="utf-8-sig") as fh:
                fh.write(lyrics + "\n")
        elif not lyrics and os.path.exists(lrc_path(path)):
            # 자막을 지운 경우: .lrc는 삭제하지 않고 이름만 바꿔 보관
            os.replace(lrc_path(path), lrc_path(path) + ".bak")
