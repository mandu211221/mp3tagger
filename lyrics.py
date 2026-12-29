"""여러 곳에서 자막(가사) 검색

LRCLIB, NetEase, 유튜브뮤직 : 곡 정보(제목·가수·길이)를 함께 주므로 일괄 자동 넣기에도 사용
벅스, 지니, 멜론 : 국내 사이트 가사 (검색 목록에 길이가 없어 0 으로 둠)
Musixmatch, Megalobiz, Genius : syncedlyrics 라이브러리 사용. 곡 정보가 없어 직접 확인용
"""
import re
import threading

import korea
import online

SOURCES = {"bugs": "벅스", "genie": "지니", "melon": "멜론", "lrclib": "LRCLIB",
           "netease": "NetEase", "ytmusic": "유튜브뮤직",
           "musixmatch": "Musixmatch", "megalobiz": "Megalobiz", "genius": "Genius"}
AUTO = ("bugs", "genie", "melon", "lrclib", "netease", "ytmusic")
last_errors = {}
CREDIT = re.compile(r"^(\[[\d:.]+\])?\s*(作词|作曲|编曲|制作人)\s*[:：].*$\n?", re.MULTILINE)


def _hit(source, track, artist, duration, synced="", plain=""):
    return {"source": SOURCES[source], "trackName": track, "artistName": artist,
            "duration": duration, "syncedLyrics": synced, "plainLyrics": plain}


def _lrclib(query, artist, title):
    if query:
        found = online.search_lyrics(query=query)
    else:
        found = online.search_lyrics(artist=artist, title=title)
    return [{**h, "source": SOURCES["lrclib"]} for h in found]


def _netease(query, artist, title):
    headers = {"Referer": "https://music.163.com/", "User-Agent": "Mozilla/5.0"}
    r = online.session.get("https://music.163.com/api/search/pc", headers=headers, timeout=15,
                           params={"s": query or f"{artist} {title}".strip(),
                                   "type": 1, "limit": 5, "offset": 0})
    r.raise_for_status()
    out = []
    for song in (r.json().get("result") or {}).get("songs") or []:
        r = online.session.get("https://music.163.com/api/song/lyric", headers=headers,
                               timeout=15, params={"id": song["id"], "lv": 1})
        r.raise_for_status()
        text = CREDIT.sub("", (r.json().get("lrc") or {}).get("lyric") or "").strip()
        if not text or "纯音乐" in text:  # 가사 없음 / 연주곡
            continue
        synced = bool(re.search(r"\[\d+:\d+", text))
        out.append(_hit("netease", song.get("name", ""),
                        ", ".join(a.get("name", "") for a in song.get("artists", [])),
                        song.get("duration", 0) / 1000,
                        text if synced else "", "" if synced else text))
    return out


def _korea(source, query, artist, title):
    term = query or f"{artist} {title}".strip()
    if source == "melon":
        out = []
        for track, singer, song_id in korea.melon_songs(term):
            plain = korea.melon_lyrics(song_id)
            if plain:
                out.append(_hit(source, track, singer, 0, "", plain))
        return out
    find = korea.bugs if source == "bugs" else korea.genie
    # 검색 목록에는 곡 길이가 없어 0 으로 둠
    return [_hit(source, track, singer, 0, synced, plain)
            for track, singer, synced, plain in find(term)]


def _ytmusic(query, artist, title):
    import world  # 순환 import를 막기 위해 함수 안에서 불러옴
    term = query or f"{artist} {title}".strip()
    return [_hit("ytmusic", track, singer, duration, synced, plain)
            for track, singer, duration, synced, plain in world.ytmusic_lyrics(term)]


def _library(source, query, artist, title):
    import syncedlyrics
    term = query or f"{title} {artist}".strip()
    text = syncedlyrics.search(term, providers=[SOURCES[source]])
    if not text:
        return []
    synced = bool(re.search(r"\[\d+:\d+", text))
    return [_hit(source, term, "(곡 정보 없음 - 내용 확인)", 0,
                 text if synced else "", "" if synced else text)]


def search(sources, query="", artist="", title="", timeout=25):
    """선택한 곳을 동시에 검색. (결과, 실패한 곳) 반환"""
    results, errors = {}, {}

    def one(name):
        try:
            if name in ("bugs", "genie", "melon"):
                results[name] = _korea(name, query, artist, title)
            elif name == "lrclib":
                results[name] = _lrclib(query, artist, title)
            elif name == "netease":
                results[name] = _netease(query, artist, title)
            elif name == "ytmusic":
                results[name] = _ytmusic(query, artist, title)
            else:
                results[name] = _library(name, query, artist, title)
        except Exception as e:
            errors[name] = f"{type(e).__name__}: {e}"

    names = [n for n in SOURCES if n in sources]
    threads = [threading.Thread(target=one, args=(n,), daemon=True) for n in names]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)  # 응답 없는 사이트 때문에 멈추지 않도록
    hits = [h for n in names for h in results.get(n, [])]
    hits.sort(key=lambda h: not h.get("syncedLyrics"))
    last_errors.clear()
    last_errors.update(errors)
    failed = [SOURCES[n] for n in names if n not in results]
    return hits, failed
