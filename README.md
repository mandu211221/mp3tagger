<div align="center">
  <img src="docs/screenshots/banner.png" alt="음악 태그·자막 편집기" width="100%">
</div>

# 음악 태그·자막 편집기

인터넷에서 **태그·앨범아트·동기화 자막(.lrc)** 을 찾아 넣고, **내장 플레이어**로 바로 확인하고, **중복 정리와 파일명 자동 변경**까지 한 번에 하는 Windows용 음악 정리 프로그램입니다. Python과 PySide6로 만들었습니다.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6%206-41CD52?logo=qt&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)
![Version](https://img.shields.io/badge/version-2026.3-blue)

---

## 주요 기능

| 기능 | 설명 |
|---|---|
| 태그 편집·자동 채우기 | 제목·가수·앨범·앨범가수·연도·트랙·장르를 편집하고, 애플뮤직(iTunes)·스포티파이·유튜브뮤직에서 곡을 찾아 채웁니다. 여러 곡을 골라 바꾼 항목만 일괄 적용할 수도 있습니다. |
| 동기화 자막(.lrc) | 벅스·지니·멜론·LRCLIB·NetEase·유튜브뮤직 등에서 가사를 찾아 `.lrc` 파일과 내장 가사로 저장합니다. 시간 정보를 직접 찍는 [시간 찍기]와 음성인식(Whisper, 선택)도 지원합니다. |
| 앨범아트 | iTunes·Deezer·벅스·지니·멜론·스포티파이·유튜브뮤직에서 그림을 검색해 미리 보고 넣습니다. |
| 내장 플레이어 | 곡 목록을 더블클릭하면 바로 재생됩니다. 재생 중인 가사 줄이 강조되고, 자막 줄을 클릭하면 그 시간부터 재생됩니다. |
| 파일명 자동 변경 | 태그를 지정하면 파일 이름을 `가수 - 제목.확장자`로 바꿉니다(트랙번호 없음, 같은 이름은 `(2)`, `(3)`…, 같은 이름의 `.lrc`도 함께). |
| 중복 파일 정리 | 태그(제목·가수·앨범) / 파일 내용(해시) / 파일 크기 기준으로 중복을 찾아 체크한 파일만 원본째 삭제합니다. |
| 선택 곡 삭제 | 목록에서만 지우거나, 원본 파일과 `.lrc` 자막까지 완전히 삭제합니다(확인 창 필수). |
| 테마·패널 | 밝게/어둡게 테마, 오른쪽 패널 3블록(표지·재생 / 태그 / 자막)의 높이와 순서를 원하는 대로 조절합니다. |
| NAS 지원 | 집 안 SMB 공유 폴더와 외부 WebDAV 접속을 지원합니다. |

**지원 형식:** mp3, flac, m4a, m4b, mp4, ogg, opus, wav, aiff, wma, ape, wv, dsf (13가지)

---

## 화면

### 메인 화면 — 어둡게 (기본)
표지·재생, 태그, 자막(가사) 세 블록을 한 화면에서 다룹니다.

![메인 화면 (어둡게)](docs/screenshots/main_dark.png)

### 메인 화면 — 밝게, 자막 줄 목록
자막 탭에서 줄을 고르면 그 시간부터 재생되고, 재생 중에는 지금 줄이 목록에서 선택됩니다.

![메인 화면 (밝게)](docs/screenshots/main_light.png)

### 인터넷 태그 검색
![인터넷 태그 검색](docs/screenshots/tag_search.png)

### 중복 파일 찾기
![중복 파일 찾기](docs/screenshots/duplicate_finder.png)

### 설정 (NAS·검색 사이트·테마)
![설정 탭](docs/screenshots/settings_dark.png)

---

## 설치 및 실행

### 방법 1 — 압축본으로 바로 실행 (권장)
1. [Releases](https://github.com/zerowar80/mp3tagger/releases/latest) 에서 최신 `mp3tagger_*.zip` 을 내려받아 압축을 풉니다.
2. `run.bat` 을 더블클릭합니다. (처음 한 번은 필요한 구성요소를 내려받느라 시간이 걸립니다)
3. 음성인식 자막 생성까지 쓰려면 `install_whisper.bat` 을 한 번 실행합니다.
4. exe로 만들려면 `build_exe.bat` 을 실행합니다. (결과: `dist\Mp3Tagger\Mp3Tagger.exe`, 음성인식 제외)

> **준비물:** [python.org](https://www.python.org/) 에서 Python 3.11 이상을 설치할 때 `py` launcher를 포함해야 합니다.

### 방법 2 — 저장소에서 직접 실행
```bat
git clone https://github.com/zerowar80/mp3tagger.git
cd mp3tagger
run.bat
```

### 직접 실행 (개발용)
```bat
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

---

## 사용법 요약

- **태그 편집:** 곡 선택 → 수정 → **[저장]**. 여러 곡을 선택하면 바꾼 항목만 일괄 적용됩니다.
- **태그 자동 채우기:** [인터넷 태그 검색] → 고르기 → [저장]. 여러 곡은 [태그 자동 채우기 (일괄)].
- **자막 넣기:** [인터넷 자막 검색] → 골라서 확인 → [저장]. 여러 곡은 [선택한 곡에 인터넷 자막 자동 넣기].
- **일괄 넣기 확인 창:** 이미 값이 있는 곡도 바꿀지 물어봅니다. [아니오]는 있는 곡을 건너뛰고, [예]는 찾은 것으로 덮어씁니다(찾지 못한 값은 지우지 않음).
- **재생:** [표지·재생] 블록의 [재생] 탭 또는 곡 목록 **더블클릭**. [◀ 0.5초]·[0.5초 ▶]로 이동하고, [선택 줄부터]·[다음 줄 재생]·[시간 찍기]로 자막을 맞춥니다. 재생에는 [저장] 전의 입력창 내용이 쓰입니다.
- **파일 삭제:** [선택한 곡 삭제] (표에서 `Delete` 키·우클릭도 가능) → 확인 창에서 **[파일도 삭제]** 를 누르면 원본과 같은 이름의 `.lrc` 까지 완전히 삭제됩니다(휴지통으로 가지 않으며 되돌릴 수 없음). 같은 이름의 다른 형식 곡이 남아 있으면 `.lrc` 는 남깁니다.
- **중복 파일 찾기:** 기준(태그/해시/크기) 선택 → [중복 검색] → 삭제할 파일에 체크 → [선택한 파일 삭제].
- **파일명 자동 변경:** [태그] 블록의 `파일명도 가수 - 제목으로 바꾸기`가 켜져 있으면(기본) 태그를 지정할 때 파일 이름도 `가수 - 제목.확장자`로 바뀝니다. 태그 값 자체는 [저장]을 눌러야 파일에 기록됩니다.
- **정렬:** 표 위의 제목(파일명·제목·가수·앨범·길이·자막)을 누르면 정렬, 다시 누르면 반대 순서.
- **테마:** [설정 → 화면 → 테마]에서 밝게·어둡게를 바꾸면 바로 반영됩니다(기본: 어둡게). **[설정 저장]** 을 눌러야 다음에 켤 때도 유지됩니다.

더 자세한 내용은 [docs/USAGE.md](docs/USAGE.md) 를 참고하세요.

---

## NAS 설정

| 접속 방식 | 입력할 것 |
|---|---|
| 집 안 (SMB) | NAS 주소, 폴더(공유 폴더 이름), 아이디, 비밀번호 |
| 외부 (WebDAV) | 도메인 주소, 포트 번호, 폴더, 아이디, 비밀번호 |

- 탐색기 주소창에 `\\NAS이름\공유폴더` 를 입력해 로그인한 뒤, 프로그램 경로창에 같은 주소를 넣고 [불러오기].
- 외부 접속은 NAS에서 WebDAV를 켜고, 공유기에서 그 포트를 NAS로 포트포워딩해야 합니다. 고른 곡을 PC 임시폴더로 받아 편집하고 [저장]하면 NAS로 다시 올립니다.
- 비밀번호는 Windows 자격 증명 관리자(keyring)에 저장됩니다.
- 2단계 인증 계정은 로그인이 안 될 수 있으니, 음악 폴더 권한만 있는 별도 계정을 권장합니다.

---

## 주의사항

- 파일을 **직접 수정**합니다. 처음에는 복사한 폴더로 시험해 보세요.
- [파일도 삭제]와 [선택한 파일 삭제]는 **휴지통을 거치지 않으며 되돌릴 수 없습니다.**
- 자막 출처: 벅스·지니·멜론·LRCLIB·NetEase·유튜브뮤직·Musixmatch·Megalobiz·Genius / 태그 출처: 애플뮤직(iTunes)·스포티파이·유튜브뮤직. 없는 곡도 있습니다.
- 벅스·지니·멜론·Musixmatch 등은 공식 API가 아니라 웹페이지를 읽는 방식이라 사이트 사정에 따라 갑자기 동작하지 않을 수 있습니다. `check_sites.bat` 으로 어느 사이트가 되는지 점검할 수 있습니다.
- 플레이어에 따라 `.lrc` 파일만 읽거나 내장 가사만 읽으므로 둘 다 저장하는 것이 안전합니다.
- 스포티파이를 쓰려면 [developer.spotify.com](https://developer.spotify.com/) 에서 앱을 만들어 Client ID와 Client Secret을 설정 탭에 입력해야 합니다.
- 국내 사이트(벅스·지니·멜론) 일괄 자막 넣기는 개인 용도로만 사용하세요.

---

## 프로젝트 구조

```text
mp3tagger/
├─ app.py            메인 창 (곡 목록, 태그/자막 편집, 검색·저장 흐름)
├─ core.py           태그·가사 읽기/쓰기, 삭제, 파일명 변경, 공통 함수
├─ player.py         내장 재생기와 자막 동기화 표시
├─ duplicates.py     중복 파일 찾기 창
├─ online.py         인터넷 태그·앨범아트 검색 (iTunes·Deezer·Spotify·YouTube Music)
├─ lyrics.py         자막 검색 통합 (LRCLIB·NetEase 등)
├─ korea.py          국내 사이트 검색 (벅스·지니·멜론)
├─ world.py          글로벌 사이트 검색 (스포티파이·유튜브뮤직)
├─ art_picker.py     앨범아트 검색 결과 창
├─ nas.py            설정 저장, NAS 로그인(SMB), 외부 접속(WebDAV)
├─ settings_tab.py   설정 탭, NAS에서 가져오기 창
├─ style.py          밝게/어둡게 테마와 공통 스타일
├─ speech.py         음성인식 자막 생성 (선택: faster-whisper)
├─ check_sites.py    자막 검색 사이트 점검
├─ requirements.txt  필요한 파이썬 패키지
├─ run.bat           실행 (가상환경 생성 + 패키지 설치 + 실행)
├─ install_whisper.bat  음성인식 패키지 설치
├─ build_exe.bat     PyInstaller로 exe 빌드
└─ docs/             사용 설명서와 스크린샷
```

**기술 스택:** Python 3.11+ · PySide6 · mutagen(태그) · requests · BeautifulSoup4 · syncedlyrics · ytmusicapi · keyring

---

## 라이선스

[MIT License](LICENSE) — 자유롭게 사용·수정·배포할 수 있습니다.
