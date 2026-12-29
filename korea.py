"""국내 사이트 검색 (벅스, 지니, 멜론): 자막·앨범아트·태그

공식 API가 아니라 웹페이지를 읽는 방식이라 사이트가 바뀌면 고쳐야 함.
"""
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

import online
from core import stamp

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
           "Accept-Language": "ko-KR,ko;q=0.9"}


def _get(url, **params):
    r = online.session.get(url, params=params, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r


def _plain_get(url, encoding="utf-8", **params):
    """상세 페이지용: 여러 스레드에서 동시에 불러도 안전하도록 별도 연결을 쓴다"""
    r = requests.get(url, params=params, headers=HEADERS, timeout=15)
    r.raise_for_status()
    if encoding:
        r.encoding = encoding
    return r


def _bugs_get(url, **params):
    """벅스는 첫 요청에 429·연결 끊김과 쿠키를 주고 잠시 뒤 다시 요청해야 본문이 온다"""
    r = None
    for attempt in range(5):
        try:
            r = online.session.get(url, params=params, headers=HEADERS, timeout=15)
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(1.0)
            continue
        if r.status_code == 429:
            time.sleep(1.0)
            continue
        r.raise_for_status()
        if "잠시만 기다려 주세요" in r.content.decode("utf-8", "replace")[:3000]:
            time.sleep(1.0)
            continue
        return r
    r.raise_for_status()
    return r


def _seconds(text):
    """'4:13' 또는 '1:02:03' -> 초. 모르면 0"""
    try:
        parts = [int(p) for p in str(text).strip().split(":")]
    except ValueError:
        return 0
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


def _tag(title, artist="", album="", date="", track="", genre="", duration=0, art=""):
    """태그 검색 결과 한 곡 (iTunes 결과와 같은 형식)"""
    title, artist = _clean(title), _clean(artist)
    return {"title": title, "artist": artist, "album": _clean(album),
            "albumartist": artist, "date": str(date or ""), "track": str(track or ""),
            "genre": _clean(genre), "duration": int(duration or 0), "art": art or ""}


_PAGE_MOVE = re.compile(r"\s*-\s*페이지 이동\s*$")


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
    r = _bugs_get("https://music.bugs.co.kr/search/track", q=term)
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


# ---------- 태그 검색 ----------
# 목록 페이지에는 제목·가수·앨범·표지가 있고, 길이·장르·발매일·수록 번호는
# 상세 페이지에서 가져온다. 상세 페이지는 곡마다 한 번, 같은 앨범은 한 번만 요청한다.

def _bugs_track_info(track_id):
    """벅스 곡 상세: (재생시간 초, 발매 연도)"""
    try:
        text = _bugs_get(f"https://music.bugs.co.kr/track/{track_id}").text
    except Exception:
        return 0, ""
    m = re.search(r"재생 시간\s*</th>\s*<td[^>]*>\s*<time[^>]*>([\d:]+)</time>", text, re.S)
    duration = _seconds(m.group(1)) if m else 0
    m = re.search(r"발매일\s*(\d{4})[.\-/]\d{1,2}[.\-/]\d{1,2}", text)
    return duration, (m.group(1) if m else "")


def _bugs_album_info(album_id):
    """벅스 앨범 상세: (장르, {trackId: 수록 번호})"""
    try:
        text = _bugs_get(f"https://music.bugs.co.kr/album/{album_id}").text
    except Exception:
        return "", {}
    m = re.search(r"<th[^>]*>\s*장르\s*</th>\s*<td[^>]*>(.*?)</td>", text, re.S)
    genre = _clean(re.sub(r"<[^>]+>", " ", m.group(1))) if m else ""
    tracks = {}
    for m in re.finditer(r'<tr\b[^>]*trackId="(\d+)"[^>]*>(.*?)</tr>', text, re.S):
        no = re.search(r'class="trackIndex"[^>]*>.*?<em>(\d+)</em>', m.group(2), re.S)
        if no:
            tracks[m.group(1)] = no.group(1)
    return genre, tracks


def bugs_tags(query, limit=8):
    """벅스 곡 태그 검색"""
    r = _bugs_get("https://music.bugs.co.kr/search/track", q=query)
    rows = re.findall(r'<tr\b[^>]*trackId="\d+".*?</tr>', r.text, re.S)
    picked, album_ids = [], []
    for row in rows[:limit]:
        track_id = re.search(r'trackId="(\d+)"', row)
        title = re.search(r'<p class="title"[^>]*>\s*<a\b[^>]*title="([^"]+)"', row)
        if not (track_id and title):
            continue
        artist = re.search(r'<p class="artist">\s*<a\b[^>]*title="([^"]+)"', row)
        album = re.search(r'class="album"\s+title="([^"]+)"', row)
        album_id = re.search(r'albumId="(\d+)"', row)
        img = re.search(r'https://image\.bugsm\.co\.kr/album/images/\d+/([^"?\s]+)', row)
        aid = album_id.group(1) if album_id else ""
        if aid and aid not in album_ids:
            album_ids.append(aid)
        picked.append({"track_id": track_id.group(1), "title": title.group(1),
                       "artist": artist.group(1) if artist else "",
                       "album": album.group(1) if album else "", "album_id": aid,
                       "art": f"https://image.bugsm.co.kr/album/images/600/{img.group(1)}" if img else ""})
    if not picked:
        return []
    with ThreadPoolExecutor(max_workers=4) as pool:
        track_futs = {p["track_id"]: pool.submit(_bugs_track_info, p["track_id"]) for p in picked}
        album_futs = {aid: pool.submit(_bugs_album_info, aid) for aid in album_ids}
        out = []
        for p in picked:
            try:
                duration, date = track_futs[p["track_id"]].result()
            except Exception:
                duration, date = 0, ""
            genre, track_no = "", ""
            if p["album_id"] in album_futs:
                try:
                    genre, tracks = album_futs[p["album_id"]].result()
                    track_no = tracks.get(p["track_id"], "")
                except Exception:
                    pass
            out.append(_tag(p["title"], p["artist"], p["album"], date, track_no,
                            genre, duration, p["art"]))
    return out


def _genie_song_info(song_id):
    """지니 곡 상세: (장르, 재생시간 초, 가수)"""
    try:
        text = _plain_get("https://www.genie.co.kr/detail/songInfo", xgnm=song_id).text
    except Exception:
        return "", 0, ""
    genre, duration, artist = "", 0, ""
    for m in re.finditer(r'<span class="attr">\s*<img\b[^>]*\balt="([^"]+)"[^>]*>\s*</span>\s*'
                         r'<span class="value">(.*?)</span>', text, re.S):
        key, value = _clean(m.group(1)), _clean(re.sub(r"<[^>]+>", " ", m.group(2)))
        if key == "가수":
            artist = value
        elif key == "장르":
            genre = value
        elif key == "재생시간":
            duration = _seconds(value)
    return genre, duration, artist


def _genie_album_info(album_id):
    """지니 앨범 상세: (발매 연도, {songId: 수록 번호})"""
    try:
        text = _plain_get("https://www.genie.co.kr/detail/albumInfo", axnm=album_id).text
    except Exception:
        return "", {}
    soup = BeautifulSoup(text, "html.parser")
    date = ""
    for li in soup.select("ul.info-data li"):
        m = re.search(r"\b(\d{4})\.\d{2}\.\d{2}\b", li.get_text(" ", strip=True))
        if m:
            date = m.group(1)
            break
    tracks = {}
    for tr in soup.select("table.list-wrap tbody tr[songid]"):
        no = tr.select_one("td.number")
        m = re.search(r"\d+", no.get_text(" ", strip=True)) if no else None
        if tr.get("songid") and m:
            tracks[tr.get("songid")] = m.group(0)
    return date, tracks


def genie_tags(query, limit=8):
    """지니 곡 태그 검색"""
    r = _get("https://www.genie.co.kr/search/searchSong", query=query)
    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "html.parser")
    picked, album_ids = [], []
    for row in soup.select("tr.list[songid]")[:limit]:
        sid = row.get("songid") or ""
        title = row.select_one("a.title")
        if not (sid and title):
            continue
        artist, album, img = row.select_one("a.artist"), row.select_one("a.albumtitle"), row.select_one("img")
        art = ""
        if img:
            src = img.get("src") or ""
            if src.startswith("//"):
                art = "https:" + src
            elif src.startswith("/"):
                art = "https://image.genie.co.kr" + src
            else:
                art = src
        album_id = ""
        for a in row.select("a"):
            m = re.search(r"fnViewAlbumLayer\('(\d+)'\)", a.get("onclick") or "")
            if m:
                album_id = m.group(1)
                break
        if album_id and album_id not in album_ids:
            album_ids.append(album_id)
        picked.append({"song_id": sid, "album_id": album_id, "title": _text(title),
                       "artist": _text(artist), "album": _text(album), "art": art})
    if not picked:
        return []
    with ThreadPoolExecutor(max_workers=4) as pool:
        song_futs = {p["song_id"]: pool.submit(_genie_song_info, p["song_id"]) for p in picked}
        album_futs = {aid: pool.submit(_genie_album_info, aid) for aid in album_ids}
        out = []
        for p in picked:
            try:
                genre, duration, _artist = song_futs[p["song_id"]].result()
            except Exception:
                genre, duration = "", 0
            date, track_no = "", ""
            if p["album_id"] in album_futs:
                try:
                    date, tracks = album_futs[p["album_id"]].result()
                    track_no = tracks.get(p["song_id"], "")
                except Exception:
                    pass
            out.append(_tag(p["title"], p["artist"], p["album"], date, track_no,
                            genre, duration, p["art"]))
    return out


def _melon_song_info(song_id):
    """멜론 곡 상세: 앨범·발매 연도·장르·표지. (멜론은 재생시간을 주지 않는다)"""
    try:
        text = _plain_get("https://www.melon.com/song/detail.htm", songId=song_id).text
    except Exception:
        return {}
    soup = BeautifulSoup(text, "html.parser")
    info = {}
    for dt in soup.select(".list dt"):
        dd = dt.find_next_sibling("dd")
        if dd:
            info[_clean(dt.get_text(" ", strip=True))] = _clean(dd.get_text(" ", strip=True))
    og = soup.select_one('meta[property="og:image"]')
    m = re.search(r"(\d{4})", info.get("발매일", ""))
    return {"album": info.get("앨범", ""), "date": m.group(1) if m else "",
            "genre": info.get("장르", ""), "art": (og.get("content") or "") if og else ""}


def _melon_album_tracks(album_id):
    """멜론 앨범 상세: {songId: 수록 번호}"""
    try:
        text = _plain_get("https://www.melon.com/album/detail.htm", albumId=album_id).text
    except Exception:
        return {}
    soup = BeautifulSoup(text, "html.parser")
    tracks = {}
    for tr in soup.select("div.d_song_list tbody tr"):
        box = tr.select_one("input.input_check")
        rank = tr.select_one("span.rank")
        m = re.search(r"\d+", rank.get_text(" ", strip=True)) if rank else None
        if box and box.get("value") and m:
            tracks[box.get("value")] = m.group(0)
    return tracks


def melon_tags(query, limit=8):
    """멜론 곡 태그 검색. 재생시간은 멜론이 제공하지 않아 0(모름)으로 둔다"""
    r = _plain_get("https://www.melon.com/search/song/index.htm", q=query)
    text = r.text
    picked, album_ids = [], []
    for row in re.findall(r"<tr[^>]*>.*?</tr>", text, re.S):
        if 'name="input_check"' not in row or "d_checkall" in row:
            continue
        play = re.search(r"melon\.play\.playSong\('\d+',(\d+)\)", row)
        title = re.search(r'class="fc_gray"[^>]*title="([^"]+)"', row)
        if not (play and title):
            continue
        artists = []
        for m in re.finditer(r'goArtistDetail\(\'\d+\'\)[^>]*title="([^"]+)"', row):
            name = _clean(_PAGE_MOVE.sub("", m.group(1)))
            if name and name not in artists:
                artists.append(name)
        if not artists:
            for m in re.finditer(r'goArtistDetail\(\'\d+\'\)[^>]*>(.*?)</a>', row, re.S):
                name = _clean(re.sub(r"<[^>]+>", "", m.group(1)))
                if name and name not in artists:
                    artists.append(name)
        album_id, album = "", ""
        am = re.search(r"goAlbumDetail\('(\d+)'\)[^>]*title=\"([^\"]+)\"", row)
        if am:
            album_id = am.group(1)
            album = _clean(_PAGE_MOVE.sub("", am.group(2)))
        if album_id and album_id not in album_ids:
            album_ids.append(album_id)
        picked.append({"song_id": play.group(1), "album_id": album_id, "title": title.group(1),
                       "artist": ", ".join(artists), "album": album})
        if len(picked) >= limit:
            break
    if not picked:
        return []
    with ThreadPoolExecutor(max_workers=4) as pool:
        song_futs = {p["song_id"]: pool.submit(_melon_song_info, p["song_id"]) for p in picked}
        album_futs = {aid: pool.submit(_melon_album_tracks, aid) for aid in album_ids}
        out = []
        for p in picked:
            try:
                info = song_futs[p["song_id"]].result() or {}
            except Exception:
                info = {}
            track_no = ""
            if p["album_id"] in album_futs:
                try:
                    track_no = album_futs[p["album_id"]].result().get(p["song_id"], "")
                except Exception:
                    pass
            out.append(_tag(p["title"], p["artist"], info.get("album") or p["album"],
                            info.get("date", ""), track_no, info.get("genre", ""), 0,
                            info.get("art", "")))
    return out


# ---------- 앨범아트 검색 ----------
# 벅스는 곡 단위, 지니·멜론은 앨범 단위 검색만 서버에서 페이지로 제공
_JUMP = re.compile(r"\s*-\s*페이지 이동\s*$")


def _clean(text):
    # 멜론 제목에는 불깨지기 공간(\xa0)이 섞어 옴
    return re.sub(r"\s+", " ", html.unescape(text or "").replace("\xa0", " ")).strip()


def bugs_art(query, size):
    """벅스 곡 검색: 제목·가수·앨범·표지"""
    r = _bugs_get("https://music.bugs.co.kr/search/track", q=query)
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
