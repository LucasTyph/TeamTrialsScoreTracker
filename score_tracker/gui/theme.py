"""Colours, fonts and the application stylesheet.

The look is a racecourse: deep green around the track, mown turf (and soil for
Dirt) where the racers are, chalk-white rails and text, and yellow for the one
thing to look at or press.
"""

from ..config import ASSETS_DIR

BG = "#0B3324"  # around the track
SURFACE = "#10402D"  # panels
SURFACE_2 = "#14523A"
SURFACE_3 = "#1C6447"  # hovered and selected
BORDER = "#2F7055"
TEXT = "#F4F8F0"  # chalk
MUTED = "#BFD8C8"
FAINT = "#9FC2AF"
INK = "#0B3324"  # text on chalk, yellow and the team colours
ACCENT = "#FFD84D"
ACCENT_HOVER = "#FFE485"
SUCCESS = "#A6EE7E"
WARNING = "#FFD84D"
DANGER = "#FFA596"

# The mown stripes of a lane, light and dark
TURF = ("#14523A", "#175A40")
SOIL = ("#6B4527", "#724B2C")
POST = "#C62828"  # the winning post's red bands

DISTANCE_COLORS = {
    "Sprint": "#FFA27A",
    "Mile": "#8CCBFF",
    "Medium": "#A6EE7E",
    "Long": "#D3BBFF",
    "Dirt": "#F3C98B",
    "": FAINT,
}

# Bahnschrift ships with Windows 10 and 11. Segoe UI Symbol has the ★ it lacks.
BODY_FAMILIES = ["Bahnschrift", "Segoe UI", "Segoe UI Symbol"]
DISPLAY_FAMILIES = ["Bahnschrift SemiBold SemiCondensed", "Bahnschrift", "Segoe UI Semibold", "Segoe UI Symbol"]
BODY_FONT, DISPLAY_FONT = (", ".join(f'"{f}"' for f in families) for families in (BODY_FAMILIES, DISPLAY_FAMILIES))


def distance_color(distance) -> str:
    return DISTANCE_COLORS.get(distance or "", FAINT)


def ground(distance) -> tuple[str, str]:
    """The two stripe colours of a team's lane."""
    return SOIL if distance == "Dirt" else TURF


def dim(hex_color, keep=0.65) -> str:
    """A colour faded into the page's background."""
    pairs = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (hex_color, BG)]
    return "#" + "".join(f"{round(a * keep + b * (1 - keep)):02X}" for a, b in zip(*pairs))


def rgba(hex_color, alpha) -> str:
    """CSS rgba() for a #rrggbb colour (Qt reads #rrggbbaa as #aarrggbb)."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


def _asset(name) -> str:
    return (ASSETS_DIR / name).as_posix()


STYLESHEET = f"""
* {{
    font-family: {BODY_FONT};
    font-size: 10.5pt;
    color: {TEXT};
}}
QMainWindow, QDialog, QMessageBox, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{
    background: {BG};
}}
QWidget#topbar {{ background: {BG}; }}
QLabel#appTitle {{ font-family: {DISPLAY_FONT}; font-size: 15pt; }}
QPushButton#navButton {{
    padding: 0 18px;
    min-height: 38px;
    border: 1px solid transparent;
    border-radius: 20px;
    background: transparent;
    color: {TEXT};
}}
QPushButton#navButton:hover {{ background: {SURFACE_2}; }}
QPushButton#navButton:checked {{ background: {TEXT}; color: {INK}; }}
QPushButton#navButton:focus {{ border-color: {ACCENT}; }}

QLabel#h2 {{ font-family: {DISPLAY_FONT}; font-size: 15pt; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#faint {{ color: {FAINT}; font-size: 9.5pt; }}
QLabel#hero {{ font-family: {DISPLAY_FONT}; font-size: 54pt; color: {ACCENT}; }}
QLabel#heroSide {{ font-family: {DISPLAY_FONT}; font-size: 24pt; }}
QLabel#statValue {{ font-family: {DISPLAY_FONT}; font-size: 20pt; }}
QLabel#score {{ font-family: {DISPLAY_FONT}; font-size: 23pt; }}
QLabel#statLabel {{ color: {MUTED}; font-size: 9.5pt; }}
QLabel#archetype {{ color: {ACCENT}; }}
QLabel#badge {{
    border-radius: 10px; padding: 2px 10px; font-size: 9pt; color: {INK};
}}

QFrame#panel {{ background: {SURFACE}; border: none; border-radius: 10px; }}
QFrame#tile {{ background: {SURFACE}; border: none; border-radius: 8px; }}

/* Rows to review: chalk, so they stand out from the course */
QFrame#review {{ background: {TEXT}; border: none; border-radius: 10px; }}
QFrame#review QLabel {{ color: {INK}; }}
QFrame#review QLineEdit, QFrame#review QComboBox {{
    background: #FFFFFF; color: {INK}; border-color: {INK};
}}
QFrame#review QPushButton {{ color: {INK}; border-color: {INK}; }}
QFrame#review QPushButton:hover {{ background: #DCE8DD; }}
QFrame#review QPushButton#iconButton {{ border-color: transparent; }}
QFrame#review QPushButton#primary {{ background: {INK}; color: {TEXT}; }}
QFrame#review QPushButton#primary:hover {{ background: {SURFACE_3}; }}
QFrame#review QPushButton#primary:disabled {{ background: #9DB5A6; border-color: #9DB5A6; }}

QPushButton {{
    background: transparent;
    border: 1px solid {FAINT};
    border-radius: 18px;
    min-height: 34px;
    padding: 0 16px;
}}
QPushButton:hover {{ background: {SURFACE_2}; }}
QPushButton:pressed {{ background: {SURFACE_3}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #7FA08F; border-color: {BORDER}; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: {INK}; padding: 0 22px; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:focus {{ border-color: {TEXT}; }}
QPushButton#primary:disabled {{ background: {SURFACE_2}; border-color: {SURFACE_2}; color: {FAINT}; }}
QPushButton#danger {{ color: {DANGER}; }}
QPushButton#danger:disabled {{ color: #7FA08F; }}
QPushButton#iconButton {{ padding: 0 8px; border-color: transparent; color: {MUTED}; }}
QPushButton#iconButton:hover {{ color: {TEXT}; }}
QPushButton#iconButton:focus {{ border-color: {ACCENT}; }}
QPushButton#iconButton:disabled {{ color: #7FA08F; }}
QPushButton#iconButton::menu-indicator {{ width: 0; }}
QPushButton#pill {{ padding: 0 14px; min-height: 32px; border-radius: 17px; border-color: {BORDER}; }}
QPushButton#pill:checked {{ background: {TEXT}; border-color: {TEXT}; color: {INK}; }}
QPushButton#pill:focus {{ border-color: {ACCENT}; }}
QPushButton#viewTab {{
    padding: 0 10px; min-height: 30px; border: none; border-bottom: 3px solid transparent;
    border-radius: 0; color: {MUTED};
}}
QPushButton#viewTab:hover {{ background: transparent; color: {TEXT}; }}
QPushButton#viewTab:checked {{ color: {TEXT}; border-bottom-color: {ACCENT}; }}
QPushButton#viewTab:focus {{ color: {ACCENT}; }}
QPushButton#disclosure {{
    text-align: left; padding: 0 4px 0 28px; min-height: 44px; border: none; border-top: 1px solid {BORDER};
    border-radius: 0; font-family: {DISPLAY_FONT}; font-size: 13pt;
}}
QPushButton#disclosure:hover {{ color: {ACCENT}; background: transparent; }}
QPushButton#disclosure:focus {{ color: {ACCENT}; }}
QPushButton#racer {{ text-align: left; border: 1px solid transparent; border-radius: 8px; padding: 0; min-height: 38px; }}
QPushButton#racer:hover {{ background: {SURFACE_2}; }}
QPushButton#racer:focus {{ border-color: {ACCENT}; }}

QPushButton#postButton {{ padding: 0; min-height: 30px; border-radius: 16px; font-size: 9.5pt; }}

/* The mini view */
QFrame#mini {{ background: {BG}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#miniCount {{ font-family: {DISPLAY_FONT}; font-size: 18pt; }}
QLabel#miniStatus {{ font-size: 9.5pt; min-height: 18px; max-height: 18px; }}
QPushButton#miniButton {{
    padding: 0; min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px;
    border-radius: 6px; border-color: transparent;
}}
QPushButton#miniButton:focus {{ border-color: {ACCENT}; }}
QPushButton#miniReview {{
    padding: 0; min-height: 18px; max-height: 18px; border: none; text-align: left; font-size: 9.5pt; color: {ACCENT};
    text-decoration: underline;
}}
QPushButton#miniReview:hover, QPushButton#miniReview:focus {{ background: transparent; color: {ACCENT_HOVER}; }}

QLineEdit, QSpinBox, QComboBox {{
    background: {BG};
    border: 1px solid {BORDER};
    border-radius: 6px;
    min-height: 32px;
    padding: 0 10px;
    selection-background-color: {ACCENT};
    selection-color: {INK};
    placeholder-text-color: {FAINT};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit#search {{ border-radius: 17px; padding: 0 14px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{_asset('chevron.png')}"); width: 12px; height: 12px; }}
QFrame#review QComboBox::down-arrow {{ image: url("{_asset('chevron-ink.png')}"); }}
QComboBox QAbstractItemView, QListView {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    selection-background-color: {SURFACE_3};
    selection-color: {TEXT};
    outline: none;
}}

QTableWidget {{
    background: transparent;
    border: none;
    gridline-color: transparent;
    selection-background-color: {SURFACE_3};
    outline: none;
}}
QTableWidget::item {{ padding: 0 7px; border-bottom: 1px solid {SURFACE_2}; }}
QTableWidget::item:selected {{ background: {SURFACE_3}; color: {TEXT}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {BG};
    color: {MUTED};
    border: none;
    border-bottom: 3px solid {TEXT};
    padding: 6px 10px;
    font-size: 9.5pt;
}}
QTableWidget#sortable QHeaderView::section:hover {{ color: {ACCENT}; }}
QHeaderView::down-arrow, QHeaderView::up-arrow {{ width: 9px; height: 9px; subcontrol-position: center right; }}
QHeaderView::up-arrow {{ image: url("{_asset('chevron-up.png')}"); }}
QHeaderView::down-arrow {{ image: url("{_asset('chevron.png')}"); }}
QTableCornerButton::section {{ background: {BG}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {SURFACE_3}; border-radius: 4px; min-height: 36px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {SURFACE_3}; border-radius: 4px; min-width: 36px; }}
QScrollBar::handle:hover {{ background: {BORDER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QFrame#toast {{ background: {TEXT}; border: none; border-radius: 10px; }}
QFrame#toast QLabel {{ color: {INK}; }}
QFrame#toast QLabel#toastTitle {{ font-family: {DISPLAY_FONT}; font-size: 12pt; }}
QFrame#toast QPushButton {{ color: {INK}; }}
QFrame#toast QPushButton:hover {{ background: #DCE8DD; }}

QCheckBox {{ spacing: 9px; color: {MUTED}; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 4px;
    border: 1px solid {FAINT}; background: {BG};
}}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{
    background: {ACCENT}; border-color: {ACCENT}; image: url("{_asset('check.png')}");
}}
QToolTip {{ background: {TEXT}; color: {INK}; border: none; padding: 6px 8px; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: {SURFACE_3}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 6px; }}
"""
