"""인터넷 검색: 곡 태그·앨범아트 = iTunes·Deezer·벅스·지니·멜론·스포티파이·유튜브뮤직
(스포티파이는 설정 탭에 Client ID/Secret 이 필요하고, 유튜브뮤직은 ytmusicapi 패키지를 사용)"""
import os
import re
import time
from collections import deque
from functools import lru_cache

import requests

session = requests.Session()
session.headers["User-Agent"] = "Mp3Tagger/1.0 (personal use)"


_calls = deque()


def _itunes(params):
    """iTunes 는 분당 요청 수가 제한되어 있어(약 20회) 간격을 조절"""
    now = time.monotonic()
    while _calls and now - _calls[0] > 60:
        _calls.popleft()
    if len(_calls) >= 18:
        time.sleep(max(0, 60 - (now - _calls.popleft())))
    _calls.append(time.monotonic())
    r = session.get("https://itunes.apple.com/search", params=params, timeout=20)
    if r.status_code in (403, 429):
        raise RuntimeError("iTunes 요청이 너무 많습니다. 1분 뒤 다시 시도하세요.")
    r.raise_for_status()
    return r.json().get("results", [])


# 파일명에 붙는 군더더기: [320k], (Official MV), (가사) 등
NOISE = re.compile(r"\[[^\]]*\]|【[^】]*】|\((?=[^)]*(?:official|m/?v|audio|lyrics?|가사|뮤비|\d+\s*k))[^)]*\)",
                   re.IGNORECASE)


def guess(info):
    """태그가 비어 있으면 '가수 - 제목.확장자' 파일명에서 추정"""
    title, artist = info.get("title", ""), info.get("artist", "")
    if not title:
        name = os.path.splitext(os.path.basename(info["path"]))[0]
        name = NOISE.sub(" ", name).replace("_", " ").strip()
        name = re.sub(r"^\d{1,3}(\s*[.-]\s*|\s+)", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        if " - " in name:
            a, title = name.split(" - ", 1)
            artist = artist or a
        else:
            title = name
    return artist.strip(), title.strip()


ALBUM_SOURCES = ("genie", "melon")  # 앨범 단위로만 검색하는 국내 사이트

# 곡 태그를 주는 사이트 (설정 탭에서 고름)
TAG_SOURCES = {"itunes": "애플뮤직(iTunes)", "spotify": "스포티파이", "ytmusic": "유튜브뮤직",
               "bugs": "벅스", "genie": "지니", "melon": "멜론"}


def art_query(info, source, multi=False):
    """앨범아트 검색어. 앨범 단위 사이트는 앨범명이 있으면 그걸로 검색"""
    artist, title = guess(info)
    album = (info.get("album") or "").strip()
    if album and (multi or source in ALBUM_SOURCES):
        return f"{artist} {album}".strip()
    return f"{artist} {title}".strip()


def search_lyrics(query="", artist="", title=""):
    if query:
        params = {"q": query}
    else:
        params = {"track_name": title}
        if artist:
            params["artist_name"] = artist
    r = session.get("https://lrclib.net/api/search", params=params, timeout=20)
    r.raise_for_status()
    hits = [h for h in r.json() if h.get("syncedLyrics") or h.get("plainLyrics")]
    return sorted(hits, key=lambda h: not h.get("syncedLyrics"))


def _norm(s):
    s = re.sub(r"\(.*?\)|\[.*?\]", "", s or "")
    return re.sub(r"[\W_]+", "", s).lower()


def best_match(info, hits):
    """일괄 처리용: 제목·가수가 맞고 길이 차이 3초 이내인 것만 인정"""
    artist, title = guess(info)
    good = []
    for h in hits:
        a, b = _norm(artist), _norm(h.get("artistName"))
        artist_ok = bool(b) and (a in b or b in a)
        if h.get("duration"):
            diff = abs(h["duration"] - info["duration"])
            fits = diff <= 3 and (not a or artist_ok)
        else:
            # 길이를 모르면 가수까지 맞아야 하고, 자막이 곡보다 길면 제외
            diff = 3
            times = [int(m) * 60 + int(s) for m, s in
                     re.findall(r"\[(\d+):(\d+)", h.get("syncedLyrics") or "")]
            fits = bool(a) and artist_ok and (not times or max(times) <= info["duration"] + 2)
        if _norm(h.get("trackName")) == _norm(title) and fits:
            good.append((not h.get("syncedLyrics"), diff, len(good), h))
    return min(good)[3] if good else None


@lru_cache(maxsize=500)
def _search_tags(query, sources):
    results, errors = [], []
    for source in sources:
        try:
            if source == "itunes":
                results += _itunes_tags(query)
            elif source == "spotify":
                # 순환 import를 막기 위해 함수 안에서 불러옴
                from world import spotify_creds, spotify_tags
                results += spotify_tags(query, *spotify_creds())
            elif source == "ytmusic":
                from world import ytmusic_tags
                results += ytmusic_tags(query)
            elif source in ("bugs", "genie", "melon"):
                from korea import bugs_tags, genie_tags, melon_tags
                results += {"bugs": bugs_tags, "genie": genie_tags,
                            "melon": melon_tags}[source](query)
        except Exception as e:
            errors.append(f"{TAG_SOURCES.get(source, source)}: {e}")
    if not results and errors:
        raise RuntimeError("; ".join(errors))
    return results


def _itunes_tags(query):
    results = _itunes({"term": query, "country": "KR", "media": "music",
                       "entity": "song", "limit": 25, "lang": "ko_kr"})
    return [{"title": x.get("trackName", ""), "artist": x.get("artistName", ""),
             "album": x.get("collectionName", ""),
             "albumartist": x.get("collectionArtistName") or x.get("artistName", ""),
             "date": x.get("releaseDate", "")[:4],
             "track": str(x.get("trackNumber", "")),
             "genre": x.get("primaryGenreName", ""),
             "duration": x.get("trackTimeMillis", 0) / 1000,
             "art": x.get("artworkUrl100", "").replace("100x100", "600x600")}
            for x in results]


def search_tags(query, sources=TAG_SOURCES):
    """선택한 사이트에서 곡 태그 검색. 한 사이트가 실패해도 나머지로 이어간다"""
    return _search_tags(query, tuple(sources))


def _length_gap(info, hit):
    """검색 결과와 실제 파일의 길이 차이. 결과에 길이가 없으면 모름(None)"""
    if not hit.get("duration"):
        return None
    return abs(hit["duration"] - info["duration"])


def rank_tags(info, hits):
    """제목이 같고 길이가 비슷한 순서로 정렬"""
    title = _norm(guess(info)[1])
    return sorted(hits, key=lambda h: (_norm(h["title"]) != title,
                                       _length_gap(info, h) is None,
                                       _length_gap(info, h) or 0))


def sure_tag(info, hits):
    """묻지 않고 넣어도 되는 결과만 반환. 애매하면 None"""
    artist, title = guess(info)
    a, t = _norm(artist), _norm(title)
    good = []
    for h in rank_tags(info, hits):
        if _norm(h["title"]) != t:
            continue
        gap = _length_gap(info, h)
        # 길이를 모르는 결과(멜론)는 제목·가수가 맞으면 인정하되, 길이가 맞는 결과를 우선
        if gap is not None and gap > (5 if a else 3):
            continue
        good.append(h)
    if a:
        good = [h for h in good if _norm(h["artist"])
                and (a in _norm(h["artist"]) or _norm(h["artist"]) in a)]
    elif len({_norm(h["artist"]) for h in good}) > 1:
        return None  # 같은 제목을 여러 가수가 부른 경우
    return good[0] if good else None


def download(url):
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return r.content


def search_art(query, source="itunes", country="KR", size=600):
    """앨범아트 후보. thumb = 미리보기 주소, art = 저장할 큰 이미지 주소"""
    if not query:
        return []
    if source in ("bugs", "genie", "melon"):
        from korea import art_search  # 순환 import를 막기 위해 함수 안에서 불러옴
        return art_search(query, source, size)
    if source == "spotify":
        from world import spotify_creds, spotify_art
        return spotify_art(query, *spotify_creds())
    if source == "ytmusic":
        from world import ytmusic_art
        return ytmusic_art(query)
    if source == "deezer":
        r = session.get("https://api.deezer.com/search", timeout=20,
                        params={"q": query, "limit": 30})
        r.raise_for_status()
        out = []
        for x in r.json().get("data", []):
            album = x.get("album", {})
            big = album.get("cover_xl") or album.get("cover_big")
            if big:
                # Deezer 주소의 1000x1000 부분을 원하는 크기로 바꿈
                out.append({"title": x.get("title", ""), "artist": x.get("artist", {}).get("name", ""),
                            "album": album.get("title", ""),
                            "thumb": album.get("cover_medium") or big,
                            "art": big.replace("1000x1000", f"{size}x{size}")})
        return out
    results = _itunes({"term": query, "country": country, "media": "music",
                       "entity": "song", "limit": 30})
    return [{"title": x.get("trackName", ""), "artist": x.get("artistName", ""),
             "album": x.get("collectionName", ""),
             "thumb": x["artworkUrl100"].replace("100x100", "200x200"),
             "art": x["artworkUrl100"].replace("100x100", f"{size}x{size}")}
            for x in results if x.get("artworkUrl100")]


def best_art(info, hits):
    """일괄 처리용: 가수와 제목이 맞는 것만 인정, 앨범명까지 맞으면 우선.
    지니·멜론처럼 앨범 단위 결과면 제목 자리에 앨범명이 오므로 앨범명과 비교하기도 함"""
    artist, title = guess(info)
    a, t, al = _norm(artist), _norm(title), _norm(info.get("album"))
    good = [h for h in hits
            if a and (_norm(h["title"]) == t or (al and _norm(h["title"]) == al))
            and _norm(h["artist"])
            and (a in _norm(h["artist"]) or _norm(h["artist"]) in a)]
    same = [h for h in good if al and _norm(h["album"]) == al]
    return (same or good or [None])[0]
