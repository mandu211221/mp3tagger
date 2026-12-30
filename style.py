"""공통 화면 스타일 - 어둡게(기본)·밝게 테마

QApplication 에 적용하면 메인 창과 모든 대화상자에 그대로 반영된다.
테마는 [설정 → 화면 테마] 에서 고르며, QSS 와 팔레트를 함께 입혀
스크롤 바탕·탭·대화상자처럼 QSS 규칙이 없는 위젯까지 테마 색을 따라가게 한다.
"""
from PySide6.QtGui import QColor, QFont, QPalette

FONT = QFont("Malgun Gothic", 10)  # 맑은 고딕: 윈도우 기본, 한글·영문 모두 지원

# ---- 밝게 테마 (흰 바탕 + 인디고 포인트, 글자 대비는 읽기 쉽게 어둡게) ----
LIGHT = {
    "ACCENT": "#4f46e5",        # 포인트(인디고)
    "ACCENT_DARK": "#4338ca",   # 버튼 누름
    "ACCENT_DEEP": "#3730a3",
    "ACCENT_SOFT": "#eef2ff",   # 선택·호버 연한 배경
    "CANVAS": "#f3f4f8",        # 창 바탕
    "CARD": "#ffffff",          # 카드·입력창
    "LINE": "#dfe3ec",          # 테두리
    "TEXT": "#23262f",          # 기본 글자
    "MUTED": "#565d70",         # 보조 글자 (회색이 옅어 안 보이던 것을 진하게)
    "FIELD": "#3d4453",         # 필드 이름·표 머리글
    "TAB": "#565d70",
    "DISABLED_BG": "#eceef4",
    "DISABLED_TEXT": "#9298a8",
    "COVER_BG": "#f7f8fd",
    "ALT_ROW": "#fafaff",
    "GRID": "#e8eaf1",
    "HEAD_BG": "#f2f3f9",
    "BTN_TEXT": "#333844",
    "HOVER_LINE": "#b6b9f1",
    "HOVER_BG": "#f5f5fe",
    "SELECT": "#dcd9fb",        # 입력창 글자 선택 색
    "CHECK_LINE": "#b6bdcc",
    "SCROLL": "#b6bdcc",
    "SCROLL_HOVER": "#949db2",
    "PRIMARY_OFF_BG": "#c3c6f4",
    "PRIMARY_OFF_TEXT": "#f2f2f2",
    "ON_ACCENT": "#ffffff",      # 인디고 버튼 위 글자
    "TIP_BG": "#23262f",
    "TIP_TEXT": "#ffffff",
}

# ---- 어둡게 테마 (기본: 짙은 남색 바탕 + 밝은 인디고 포인트) ----
DARK = {
    "ACCENT": "#918cfb",
    "ACCENT_DARK": "#a6a2fd",
    "ACCENT_DEEP": "#7b76f1",
    "ACCENT_SOFT": "#2d3050",
    "CANVAS": "#14161f",
    "CARD": "#1d2029",
    "LINE": "#343a4e",
    "TEXT": "#e9ebf4",
    "MUTED": "#aab1c4",
    "FIELD": "#c3c9da",
    "TAB": "#9aa1b5",
    "DISABLED_BG": "#191c25",
    "DISABLED_TEXT": "#8f97ad",   # 비활성 버튼·입력창 글자 (어두운 바탕에서도 읽히게 밝게)
    "COVER_BG": "#242836",
    "ALT_ROW": "#20242f",
    "GRID": "#282d3b",
    "HEAD_BG": "#242836",
    "BTN_TEXT": "#d7dae6",
    "HOVER_LINE": "#5c61d4",
    "HOVER_BG": "#252939",
    "SELECT": "#3f4270",
    "CHECK_LINE": "#4d5470",
    "SCROLL": "#3f4560",
    "SCROLL_HOVER": "#565e80",
    "PRIMARY_OFF_BG": "#3c4066",
    "PRIMARY_OFF_TEXT": "#b4b9cf",   # 비활성 주요 버튼 글자
    "ON_ACCENT": "#171a26",      # 밝은 인디고 버튼 위 글자 (어두워야 대비가 산다)
    "TIP_BG": "#e9ebf4",
    "TIP_TEXT": "#14161f",
}

THEMES = {"밝게": LIGHT, "어둡게": DARK}


def build(p):
    """팔레트 딕셔너리로 QSS 를 만든다"""
    return f"""
QMainWindow, QDialog {{ background: {p["CANVAS"]}; }}

QLabel {{ color: {p["TEXT"]}; background: transparent; }}
QLabel#sectionTitle {{
    color: {p["ACCENT"]}; font-weight: 700; font-size: 11pt;
    border-left: 3px solid {p["ACCENT"]}; padding-left: 8px;
}}
QLabel#hint, QLabel#coverCaption {{ color: {p["MUTED"]}; }}
QLabel#versionLabel {{ color: {p["MUTED"]}; padding-right: 6px; }}
QLabel#coverBox {{
    background: {p["COVER_BG"]}; border: 1px solid {p["LINE"]}; border-radius: 8px;
    color: {p["MUTED"]};
}}

QFrame#card {{
    background: {p["CARD"]};
    border: 1px solid {p["LINE"]};
    border-radius: 10px;
}}

/* 탭 위 업데이트 알림 막대 */
QFrame#updateBanner {{
    background: {p["ACCENT_SOFT"]};
    border: 1px solid {p["ACCENT"]};
    border-radius: 8px;
}}
QFrame#updateBanner QLabel {{ color: {p["TEXT"]}; font-weight: 600; }}

QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {{
    background: {p["CARD"]};
    border: 1px solid {p["LINE"]};
    border-radius: 6px;
    padding: 5px 8px;
    color: {p["TEXT"]};
    selection-background-color: {p["SELECT"]};
    selection-color: {p["TEXT"]};
}}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {p["ACCENT"]};
}}
QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    background: {p["DISABLED_BG"]}; color: {p["DISABLED_TEXT"]};
}}
QLineEdit {{ min-height: 20px; }}
QPlainTextEdit {{ padding: 7px; }}

/* 오른쪽 패널(태그 입력줄 등)은 한 화면에 맞추어 컴팩트하게 */
QWidget#sideInner QLineEdit {{ min-height: 15px; padding: 3px 7px; }}
QLabel#fieldLabel {{ color: {p["FIELD"]}; }}
QPushButton#mini {{ padding: 4px 9px; font-size: 9pt; }}
QLabel#nowPlaying {{ color: {p["ACCENT"]}; font-weight: 700; }}

QPushButton {{
    background: {p["CARD"]};
    border: 1px solid {p["LINE"]};
    border-radius: 6px;
    padding: 6px 14px;
    color: {p["BTN_TEXT"]};
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {p["HOVER_LINE"]}; background: {p["HOVER_BG"]}; color: {p["ACCENT"]}; }}
QPushButton:pressed {{ background: {p["ACCENT_SOFT"]}; }}
QPushButton:disabled {{ color: {p["DISABLED_TEXT"]}; background: {p["DISABLED_BG"]}; border-color: {p["LINE"]}; }}
QPushButton[primary="true"] {{
    background: {p["ACCENT"]}; border: 1px solid {p["ACCENT"]}; color: {p["ON_ACCENT"]};
}}
QPushButton[primary="true"]:hover {{ background: {p["ACCENT_DARK"]}; border-color: {p["ACCENT_DARK"]}; }}
QPushButton[primary="true"]:pressed {{ background: {p["ACCENT_DEEP"]}; }}
QPushButton[primary="true"]:disabled {{ background: {p["PRIMARY_OFF_BG"]}; border-color: {p["PRIMARY_OFF_BG"]}; color: {p["PRIMARY_OFF_TEXT"]}; }}

QTableWidget {{
    background: {p["CARD"]};
    alternate-background-color: {p["ALT_ROW"]};
    border: 1px solid {p["LINE"]};
    border-radius: 8px;
    gridline-color: {p["GRID"]};
    color: {p["TEXT"]};
    selection-background-color: {p["ACCENT_SOFT"]};
    selection-color: {p["TEXT"]};
    outline: none;
}}
QTableWidget::item {{ padding: 3px 4px; }}
QTableWidget::item:selected {{ background: {p["ACCENT_SOFT"]}; color: {p["TEXT"]}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {p["HEAD_BG"]}; color: {p["FIELD"]}; padding: 7px 8px;
    border: none; border-bottom: 1px solid {p["LINE"]}; border-right: 1px solid {p["GRID"]};
    font-weight: 600;
}}
QHeaderView::section:hover {{ color: {p["ACCENT"]}; }}
QTableCornerButton::section {{ background: {p["HEAD_BG"]}; border: none; }}

QTabWidget::pane {{ border: none; background: {p["CANVAS"]}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {p["TAB"]};
    padding: 9px 22px; border: none; font-weight: 600;
}}
QTabBar::tab:selected {{ color: {p["ACCENT"]}; border-bottom: 2px solid {p["ACCENT"]}; }}
QTabBar::tab:hover:!selected {{ color: {p["ACCENT"]}; }}

QGroupBox {{
    background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 8px;
    margin-top: 12px; padding: 14px 12px 12px 12px;
    font-weight: 700; color: {p["ACCENT"]};
}}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 12px; padding: 0 5px; color: {p["ACCENT"]};
}}

QCheckBox {{ color: {p["BTN_TEXT"]}; spacing: 7px; background: transparent; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border: 1px solid {p["CHECK_LINE"]};
    border-radius: 4px; background: {p["CARD"]};
}}
QCheckBox::indicator:hover {{ border-color: {p["ACCENT"]}; }}
QCheckBox::indicator:checked {{ background: {p["ACCENT"]}; border-color: {p["ACCENT"]}; }}

QComboBox::drop-down {{ border: none; width: 22px; background: transparent; }}
QComboBox::down-arrow {{
    width: 0; height: 0; margin-right: 7px;
    border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 5px solid {p["TAB"]};
}}
QComboBox QAbstractItemView {{
    background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 6px;
    selection-background-color: {p["ACCENT_SOFT"]}; selection-color: {p["TEXT"]}; outline: none;
}}

QListWidget {{
    background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 6px;
    color: {p["TEXT"]}; outline: none;
}}
QListWidget::item {{ padding: 6px 8px; border-radius: 4px; }}
QListWidget::item:hover {{ background: {p["HOVER_BG"]}; color: {p["TEXT"]}; }}
QListWidget::item:selected {{ background: {p["ACCENT_SOFT"]}; color: {p["TEXT"]}; }}
/* 색을 안 주면 선택된 줄 글자가 팔레트의 HighlightedText(어둡게: 짙은 남색)로
   그려져 선택 배경과 구분되지 않는다 → 항상 TEXT 색으로 */

QSplitter::handle {{ background: {p["LINE"]}; }}

QScrollArea {{ border: none; background: transparent; }}
QWidget#sideInner {{ background: transparent; }}
QWidget#bottomBar {{ background: {p["CANVAS"]}; border-top: 1px solid {p["LINE"]}; }}

QSlider::groove:horizontal {{
    height: 5px; border-radius: 2px; background: {p["LINE"]};
}}
QSlider::sub-page:horizontal {{
    height: 5px; border-radius: 2px; background: {p["ACCENT"]};
}}
QSlider::handle:horizontal {{
    width: 13px; height: 13px; margin: -4px 0;
    border-radius: 7px; background: {p["ACCENT"]};
}}
QSlider::handle:horizontal:hover {{ background: {p["ACCENT_DARK"]}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p["SCROLL"]}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p["SCROLL_HOVER"]}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p["SCROLL"]}; border-radius: 5px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {p["SCROLL_HOVER"]}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QStatusBar {{ background: {p["CANVAS"]}; color: {p["TAB"]}; border-top: 1px solid {p["LINE"]}; }}
QSizeGrip {{ background: transparent; }}

QToolTip {{
    background: {p["TIP_BG"]}; color: {p["TIP_TEXT"]}; border: none;
    padding: 5px 8px; border-radius: 4px;
}}
QMenu {{ background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 6px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 4px; color: {p["BTN_TEXT"]}; }}
QMenu::item:selected {{ background: {p["ACCENT_SOFT"]}; color: {p["ACCENT_DARK"]}; }}
QDialogButtonBox QPushButton {{ min-width: 84px; }}
"""


def _palette(p):
    """QSS 규칙이 없는 위젯의 바탕색을 정하는 팔레트

    QSS 만 걸면 설정 페이지·스크롤 뷰포트·탭 바탕 같은 위젯은
    시스템 기본 흰색으로 남아 테마가 중간에 끊겨 보인다.
    """
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(p["CANVAS"]))
    pal.setColor(QPalette.WindowText, QColor(p["TEXT"]))
    pal.setColor(QPalette.Base, QColor(p["CARD"]))
    pal.setColor(QPalette.AlternateBase, QColor(p["ALT_ROW"]))
    pal.setColor(QPalette.Text, QColor(p["TEXT"]))
    pal.setColor(QPalette.Button, QColor(p["CARD"]))
    pal.setColor(QPalette.ButtonText, QColor(p["BTN_TEXT"]))
    pal.setColor(QPalette.ToolTipBase, QColor(p["TIP_BG"]))
    pal.setColor(QPalette.ToolTipText, QColor(p["TIP_TEXT"]))
    pal.setColor(QPalette.Highlight, QColor(p["ACCENT"]))
    pal.setColor(QPalette.HighlightedText, QColor(p["ON_ACCENT"]))
    pal.setColor(QPalette.PlaceholderText, QColor(p["MUTED"]))
    pal.setColor(QPalette.Link, QColor(p["ACCENT"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(p["DISABLED_TEXT"]))
    return pal


def apply(app, theme="어둡게"):
    """QApplication 에 테마를 입힌다. run.bat/앱 시작 시 한 번 호출, 테마 변경 시 다시 호출."""
    app.setStyle("Fusion")
    app.setFont(FONT)
    p = THEMES.get(theme, LIGHT)
    app.setPalette(_palette(p))   # QSS 없는 위젯의 바탕색
    app.setStyleSheet(build(p))