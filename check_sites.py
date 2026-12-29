"""자막 검색 사이트 점검: 어느 곳이 되는지 확인"""
import lyrics

word = input("검색할 '가수 제목' 입력: ").strip()
for key, name in lyrics.SOURCES.items():
    hits, failed = lyrics.search([key], query=word)
    if failed:
        print(f"[실패] {name}: {lyrics.last_errors.get(key, '응답 없음')}")
    else:
        print(f"[접속] {name}: {len(hits)}건")
        for h in hits[:3]:
            kind = "동기화" if h.get("syncedLyrics") else "일반"
            print(f"        {kind} | {h['artistName']} - {h['trackName']}")
input("Enter 를 누르면 닫힙니다.")
