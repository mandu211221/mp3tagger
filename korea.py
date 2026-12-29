"""국내 사이트 검색 (벅스, 지니, 멜론): 자막·앨범아트

공식 API가 아니라 웹페이지를 읽는 방식이라 사이트가 바뀌면 고쳐야 함.
"""
import html
import json
import re

from bs4 import BeautifulSoup

import online
from core import stamp

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def _get(url, **params):
    r = online.session.get(url, params=params, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r


def _text(node):
    if node is None:
        return ""
    value = node.get("title") or node.get_text(" ", strip=True)
    return re.sub(r"^\s*TITLE\s+", "", value).strip()


def bugs_parse_timed(text):
    """'12.34|가사＃15.00|가사' -> LRC"""
    lines = []
    for part in re.split("[＃#](?=\\d+(?:\\.\\d+)?\\|)", text):
        sec, bar, body = part.partition("|")
        if bar:
            lines.append(f"{stamp(float(sec) * 1000)}{body.strip()}")
    return "\n".join(lines)


def bugs(term, limit=5):
    """벅스 곡 검색 + 가사: (제목, 가수, 동기화 LRC, 일반) 목록"""
    _get("https://music.bugs.co.kr/")  # 검색 전에 홈을 한 번 불러야 쿠키가 생긴다
    r = _get("https://music.bugs.co.kr/search/track", q=term)
    # 행의 trackId 속성은 대소문자가 섞여 있어 클래스 선택 대신 정규식으로 찾는다
    rows = re.findall(r'<tr\b[^>]*trackId="\d+".*?</tr>', r.text, re.S)
    if not rows and "검색" not in r.text:
        raise RuntimeError("검색 화면 형식이 바뀜")
    out = []
    for row in rows[:limit]:
        track_id = re.search(r'trackId="(\d+)"', row)
        title = re.search(r'<p class="title"[^>]*>\s*<a\b[^>]*title="([^"]+)"', row)
        artist = re.search(r'<p class="artist">\s*<a\b[^>]*title="([^"]+)"', row)
        if not (track_id and title):
            continue
        synced, plain = "", ""
        for kind in ("T", "N"):  # T: 시간 정보 있음, N: 일반
            data = _get(f"https://music.bugs.co.kr/player/lyrics/{kind}/{track_id.group(1)}").json()
            text = (data or {}).get("lyrics") or ""
            if text and kind == "T":
                synced = bugs_parse_timed(text)
            elif text:
                plain = text.replace("\r\n", "\n").strip()
            if synced:
                break
        if synced or plain:
            out.append((_clean(title.group(1)),
                        _clean(artist.group(1)) if artist else "", synced, plain))
    return out


def genie_parse_timed(text):
    """'콜백({"1234":"가사", ...});' -> LRC (키는 1/1000초)"""
    start, end = text.find("{"), text.rfind("}")
    if start < 0:
        return ""
    data = json.loads(text[start:end + 1])
    return "\n".join(f"{stamp(int(ms))}{line.strip()}"
                     for ms, line in sorted(data.items(), key=lambda x: int(x[0])))


def genie(term, limit=5):
    soup = BeautifulSoup(_get("https://www.genie.co.kr/search/searchSong", query=term).text,
                         "html.parser")
    rows = soup.select("tr.list[songid]")
    if not rows and "검색" not in soup.get_text():
        raise RuntimeError("검색 화면 형식이 바뀜")
    out = []
    for row in rows[:limit]:
        res = _get("https://dn.genie.co.kr/app/purchase/get_msl.asp",
                   path="a", songid=row.get("songid"))
        res.encoding = "utf-8"
        synced = genie_parse_timed(res.text)
        if synced:
            out.append((_text(row.select_one("a.title")), _text(row.select_one("a.artist")),
                        synced, ""))
    return out


def melon_songs(term, limit=5):
    """멜론 곡 검색: (제목, 가수, songId) 목록. songId 는 가사를 받을 때 사용"""
    r = _get("https://www.melon.com/search/song/index.htm", q=term)
    out = []
    # 곡 행은 체크박스(input_check) 있는 행이고, 전체 선택 행(d_checkall)은 제외한다
    for row in re.findall(r"<tr[^>]*>.*?</tr>", r.text, re.S):
        if 'name="input_check"' not in row or "d_checkall" in row:
            continue
        play = re.search(r"melon\.play\.playSong\('\d+',(\d+)\)", row)
        title = re.search(r'class="fc_gray"[^>]*title="([^"]+)"', row)
        if not (play and title):
            continue
        # 가수 링크가 같은 이름으로 중복되어 올 수 있어 제거한다
        artists = re.findall(r"melon\.link\.goArtistDetail\('\d+'\)[^>]*>([^<]+)</a>", row)
        names = list(dict.fromkeys(name for name in (_clean(a) for a in artists) if name))
        out.append((_clean(title.group(1)), ", ".join(names), play.group(1)))
        if len(out) >= limit:
            break
    return out


def melon_lyrics(song_id):
    """멜론 곡 상세 페이지의 가사 (일반 텍스트). 가사가 없으면 "" """
    r = _get("https://www.melon.com/song/detail.htm", songId=song_id)
    m = re.search(r'id="lyricArea">(.*?)</div>', r.text, re.S)
    if not m:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", m.group(1))
    text = re.sub(r"<[^>]+>", "", text)
    lines = [_clean(line) for line in html.unescape(text).splitlines()]
    return "\n".join(line for line in lines if line).strip()


# ---------- 앨범아트 검색 ----------
# 벅스는 곡 단위, 지니·멜론은 앨범 단위 검색만 서버에서 페이지로 제공
_JUMP = re.compile(r"\s*-\s*페이지 이동\s*$")


def _clean(text):
    # 멜론 제목에는 불깨지기 공간(\xa0)이 섞어 옴
    return re.sub(r"\s+", " ", html.unescape(text or "").replace("\xa0", " ")).strip()


def bugs_art(query, size):
    """벅스 곡 검색: 제목·가수·앨범·표지. 검색 전에 홈을 한 번 불러야 쿠키가 생긴다"""
    _get("https://music.bugs.co.kr/")
    r = _get("https://music.bugs.co.kr/search/track", q=query)
    out = []
    for row in re.findall(r'<tr albumId="\d+".*?</tr>', r.text, re.S):
        img = re.search(r'https://image\.bugsm\.co\.kr/album/images/\d+/([^"?\s]+)', row)
        title = re.search(r'<p class="title"[^>]*>\s*<a\b[^>]*title="([^"]+)"', row)
        if not (img and title):
            continue
        artist = re.search(r'<p class="artist">\s*<a\b[^>]*title="([^"]+)"', row)
        album = re.search(r'class="album"\s+title="([^"]+)"', row)
        base = "https://image.bugsm.co.kr/album/images/"
        # 주소의 크기 번호(50 등)를 원하는 크기으로 바꾸면 다른 크기도 제공됨(최대 1400)
        out.append({"title": _clean(title.group(1)),
                    "artist": _clean(artist.group(1)) if artist else "",
                    "album": _clean(album.group(1)) if album else _clean(title.group(1)),
                    "thumb": f"{base}130/{img.group(1)}",
                    "art": f"{base}{min(size, 1400)}/{img.group(1)}"})
    return out


def genie_art(query, size):
    """지니 앨범 검색: 제목·가수·표지. 원본 이미지는 600x600"""
    r = _get("https://www.genie.co.kr/search/searchAlbum", query=query)
    out = []
    for li in re.findall(r'<li class="list-album">.*?</li>', r.text, re.S):
        img = re.search(r'<img src="(//image\.genie\.co\.kr/Y/IMAGE/IMG_ALBUM/[^"]+)"', li)
        dt = re.search(r'<dt class="ellipsis">\s*<a\b[^>]*>(.*?)</a>', li, re.S)
        am = re.search(r'<a\b[^>]*class="album-artist"[^>]*>(.*?)</a>', li, re.S)
        if not (img and dt):
            continue
        # /dims/... 뒤는 축소 옵션이라 빼면 원본(600x600)
        url = "https:" + img.group(1).split("/dims/")[0]
        # 제목·가수는 검색어에 따라 <span class="t_point"> 로 강조되므로 태그를 걷어낸다
        title = _clean(re.sub(r"<[^>]+>", "", dt.group(1)))
        artist = _clean(re.sub(r"<[^>]+>", "", am.group(1))) if am else ""
        out.append({"title": title, "artist": artist, "album": title,
                    "thumb": url, "art": url})
    return out


def melon_art(query, size):
    """멜론 앨범 검색: 제목·가수·표지. 원본 이미지는 500px"""
    r = _get("https://www.melon.com/search/album/index.htm", q=query)
    out = []
    for li in re.findall(r'<li class="album11_li">.*?</li>', r.text, re.S):
        img = re.search(r'<img src="(https://cdnimg\.melon\.co\.kr/[^"]+)"', li)
        # 제목 링크는 <a> 에 class="ellipsis" 가 있고 title 은 "- 페이지 이동" 으로 끝남
        title = re.search(r'<a\b[^>]*class="ellipsis"[^>]*title="([^"]+)"', li)
        if not (img and title):
            continue
        artist = re.search(r'<dd class="atistname">.*?<a\b[^>]*title="([^"]+)"', li, re.S)
        # /melon/... 뒤는 축소 옵션이라 빼면 원본(500px)
        out.append({"title": _clean(_JUMP.sub("", title.group(1))),
                    "artist": _clean(_JUMP.sub("", artist.group(1))) if artist else "",
                    "album": _clean(_JUMP.sub("", title.group(1))),
                    "thumb": img.group(1),
                    "art": img.group(1).split("/melon/")[0]})
    return out


def art_search(query, source, size=600):
    """국내 앨범아트 검색. 벅스=곡 단위, 지니·멜론=앨범 단위"""
    if source == "bugs":
        return bugs_art(query, size)
    if source == "genie":
        return genie_art(query, size)
    return melon_art(query, size)
