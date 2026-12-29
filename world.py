"""글로벌 사이트 검색 (스포티파이, 유튜브뮤직)

스포티파이는 설정 탭에 넣은 Client ID/Secret 으로 공식 Web API 를 사용한다.
앱 만들기(developer.spotify.com)에서 Client ID 와 Client Secret 을 받아 입력하면 된다.
유튜브뮤직은 ytmusicapi 패키지를 사용한다 (요청이 환경에 따라 막히기도 함).
애플뮤직은 iTunes 검색(online.py)으로 제공한다.
"""
import time

import online
from core import stamp

# 스포티파이 액세스 토큰은 만료 직전까지 재사용한다
_token = {"value": "", "expires": 0.0}


def _names(items):
    """[{"name": ...}, ...] -> '이름1, 이름2'. 영상 결과는 글자로 오는 경우도 있음"""
    if isinstance(items, str):
        return items
    return ", ".join(x.get("name", "") for x in items or [] if isinstance(x, dict))


def spotify_creds():
    """설정 탭에 저장한 스포티파이 API 자격 증명"""
    import nas  # 순환 import를 막기 위해 함수 안에서 불러옴
    s = nas.load_settings()
    return s.get("spotify_client_id", ""), s.get("spotify_client_secret", "")


# ---------- 스포티파이 ----------
def _post_token(client_id, client_secret):
    """액세스 토큰 요청. 공유 세션이 차단되는 네트워크가 있어 새 세션으로도 시도한다"""
    import requests

    def send(session):
        return session.post("https://accounts.spotify.com/api/token",
                            data={"grant_type": "client_credentials"},
                            auth=(client_id, client_secret), timeout=15)

    r = send(online.session)
    if "html" in (r.headers.get("Content-Type") or "").lower():  # 차단 페이지가 옴
        r = send(requests.Session())
    if r.status_code in (400, 401):
        raise RuntimeError("스포티파이 Client ID 또는 Client Secret 이 잘못되었습니다. 설정 탭에서 확인하세요.")
    r.raise_for_status()
    return r.json()


def _spotify_token(client_id, client_secret):
    if not (client_id and client_secret):
        raise RuntimeError("스포티파이 검색은 설정 탭에 Client ID 와 Client Secret 이 있어야 합니다.")
    now = time.monotonic()
    if _token["value"] and now < _token["expires"] - 60:
        return _token["value"]
    data = _post_token(client_id, client_secret)
    _token["value"] = data["access_token"]
    _token["expires"] = now + float(data.get("expires_in") or 3600)
    return _token["value"]


def _spotify_get(client_id, client_secret, path, **params):
    token = _spotify_token(client_id, client_secret)
    url = f"https://api.spotify.com/v1/{path}"
    headers = {"Authorization": f"Bearer {token}"}
    r = online.session.get(url, params=params, headers=headers, timeout=15)
    if r.status_code == 401:  # 토큰 만료: 한 번 새로 받아서 재시도
        _token["value"] = ""
        headers["Authorization"] = "Bearer " + _spotify_token(client_id, client_secret)
        r = online.session.get(url, params=params, headers=headers, timeout=15)
    r.raise_for_status()
    return r.json()


def spotify_tags(query, client_id="", client_secret="", limit=20):
    """스포티파이 곡 검색: 태그 + 앨범아트"""
    data = _spotify_get(client_id, client_secret, "search", q=query, type="track", limit=limit)
    out = []
    for x in (data.get("tracks") or {}).get("items") or []:
        album = x.get("album") or {}
        images = album.get("images") or []
        artist = _names(x.get("artists"))
        out.append({"title": x.get("name", ""), "artist": artist,
                    "album": album.get("name", ""), "albumartist": artist,
                    "date": (album.get("release_date") or "")[:4],
                    "track": str(x.get("track_number") or ""),
                    "genre": "",  # 스포티파이는 2024년 말부터 API 에서 장르를 제공하지 않음
                    "duration": (x.get("duration_ms") or 0) / 1000,
                    "art": images[0]["url"] if images else ""})
    return out


def spotify_art(query, client_id="", client_secret="", limit=20):
    """스포티파이 앨범 검색: 제목·가수·표지. images 는 큰 것 먼저 오므로 마지막이 미리보기용"""
    data = _spotify_get(client_id, client_secret, "search", q=query, type="album", limit=limit)
    out = []
    for x in (data.get("albums") or {}).get("items") or []:
        images = x.get("images") or []
        if not images:
            continue
        title = x.get("name", "")
        out.append({"title": title, "artist": _names(x.get("artists")), "album": title,
                    "thumb": images[-1]["url"], "art": images[0]["url"]})
    return out


# ---------- 유튜브뮤직 ----------
def _ytmusic():
    try:
        from ytmusicapi import YTMusic
    except ImportError:
        raise RuntimeError("유튜브뮤직 검색은 ytmusicapi 패키지가 있어야 합니다. (pip install ytmusicapi)")
    return YTMusic()


def _seconds(text):
    """'4:38' 또는 '1:02:03' -> 초"""
    try:
        parts = [int(p) for p in (text or "").split(":")]
    except ValueError:
        return 0
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


def ytmusic_search(query, limit=10):
    """유튜브뮤직 검색: 제목·가수·앨범·길이·videoId·썸네일.
    곡 결과가 안 나오면(환경에 따라 막히는 경우가 있음) 다른 결과에서 곡 하나를 찾아 보완한다"""
    yt = _ytmusic()
    try:
        results = yt.search(query, filter="songs", limit=limit)
    except Exception:
        results = []  # 곡 필터가 막히면 기본 검색 시도
    if not any(x.get("resultType") in ("song", "video") for x in results):
        try:
            results = yt.search(query, limit=limit)
        except Exception:
            results = []
    out = []
    for x in results:
        if x.get("resultType") not in ("song", "video"):
            continue
        video_id = x.get("videoId") or ""
        if not video_id:
            continue
        album = x.get("album")
        out.append({"title": x.get("title", ""), "artist": _names(x.get("artists")),
                    "album": album.get("name", "") if isinstance(album, dict) else "",
                    "duration": _seconds(x.get("duration")), "videoId": video_id,
                    # 썸네일은 크기 파라미터(=w600 등)를 지원하지 않음
                    "thumb": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    "art": f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"})
    if out:
        return out
    # 곡·영상이 하나도 없으면 첫 결과의 videoId 로 곡 정보를 직접 조회한다
    for x in results:
        video_id = x.get("videoId") or ""
        if not video_id:
            continue
        try:
            detail = (yt.get_song(video_id) or {}).get("videoDetails") or {}
        except Exception:
            continue
        title = detail.get("title", "")
        if not title:
            continue
        return [{"title": title, "artist": detail.get("author", ""), "album": "",
                 "duration": int(float(detail.get("lengthSeconds") or 0)), "videoId": video_id,
                 "thumb": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                 "art": f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"}]
    return []


def ytmusic_tags(query, limit=10):
    """유튜브뮤직 곡 검색: 태그 (앨범아트는 영상 썸네일)"""
    return [{"title": c["title"], "artist": c["artist"], "album": c["album"],
             "albumartist": c["artist"], "date": "", "track": "", "genre": "",
             "duration": c["duration"], "art": c["art"]}
            for c in ytmusic_search(query, limit)]


def ytmusic_art(query, limit=20):
    """유튜브뮤직 앨범아트 후보: 곡·영상의 썸네일 (고정 주소만 사용)"""
    return [{"title": c["title"], "artist": c["artist"], "album": c["album"],
             "thumb": c["thumb"], "art": c["art"]}
            for c in ytmusic_search(query, limit)]


def ytmusic_lyrics(query, limit=5):
    """유튜브뮤직 가사: [(제목, 가수, 길이 초, 동기화 LRC, 일반)]"""
    yt = _ytmusic()
    out = []
    for c in ytmusic_search(query, limit):
        try:
            watch = yt.get_watch_playlist(videoId=c["videoId"])
            browse_id = (watch or {}).get("lyrics") or ""
            data = yt.get_lyrics(browse_id, timestamps=True) if browse_id else None
        except Exception:
            continue  # 가사가 없는 영상이므로 다음 곡 시도
        if not data:
            continue
        lines = data.get("lyrics")
        synced = plain = ""
        if isinstance(lines, list):  # 타임스탬프 있음
            synced = "\n".join(f"{stamp(line.start_time)}{line.text.strip()}"
                               for line in lines if line.text.strip())
        elif isinstance(lines, str):
            plain = lines.strip()
        if synced or plain:
            out.append((c["title"], c["artist"], c["duration"], synced, plain))
    return out
