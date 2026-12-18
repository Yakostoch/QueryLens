from PySide6 import QtGui

COLORS = {
    "dark": dict(
        bg="#0b1422",
        panel="#121e30",
        field="#0d1726",
        text="#e0e8ff",
        muted="#99b2d9",
        border="#24364f",
        accent="#4b8cff",
        button="#2459ed",
        hover="#182e55",
        selection="#233f73",
        statement="#b5e875",
        success="#15803d",
        success_hover="#166534",
        success_text="#86efac",
        success_bg="#15382b",
        advice_bg="#1a2c3b",
        advice_border="#36586f",
        advice_text="#c0d8e8",
        advice_hover="#243e50",
        insufficient_bg="#482637",
        insufficient_border="#79455d",
        antipattern_card_bg="#502735",
        antipattern_border="#a95a70",
        antipattern_text="#ffe3e8",
        antipattern_hover="#633142",
        warning_bg="#342d1e",
        warning_border="#76613a",
        warning_text="#e7ce96",
    ),
    "light": dict(
        bg="#f0f3f9",
        panel="#ffffff",
        field="#f8faff",
        text="#1c2940",
        muted="#596b85",
        border="#d6deeb",
        accent="#345fc5",
        button="#345fc5",
        hover="#e5edff",
        selection="#cfdefc",
        statement="#6b9e19",
        success="#15803d",
        success_hover="#166534",
        success_text="#166534",
        success_bg="#dcfce7",
        advice_bg="#edf3f7",
        advice_border="#bacdd9",
        advice_text="#36556b",
        advice_hover="#dfeaf1",
        insufficient_bg="#6b2b43",
        insufficient_border="#89435d",
        antipattern_card_bg="#f9d8de",
        antipattern_border="#d97b8c",
        antipattern_text="#762537",
        antipattern_hover="#f8d1d9",
        warning_bg="#fcf5e7",
        warning_border="#dbc69b",
        warning_text="#705625",
    ),
}


# Применяет палитру и таблицу стилей выбранной темы приложения.
def apply_theme(app, name):
    c = COLORS[name]
    font = QtGui.QFont(app.font())
    font.setPointSize(max(11, font.pointSize()))
    font.setWeight(QtGui.QFont.Weight.Medium)
    app.setFont(font)
    palette = QtGui.QPalette()
    for role, color in {
        "Window": c["bg"],
        "WindowText": c["text"],
        "Base": c["field"],
        "AlternateBase": c["panel"],
        "Text": c["text"],
        "Button": c["panel"],
        "ButtonText": c["text"],
        "Highlight": c["selection"],
        "HighlightedText": c["text"],
        "PlaceholderText": c["muted"],
        "ToolTipBase": c["panel"],
        "ToolTipText": c["text"],
        "Mid": c["border"],
        "Link": c["accent"],
    }.items():
        palette.setColor(getattr(QtGui.QPalette.ColorRole, role), QtGui.QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(
        """
        QWidget { color: %(text)s; }
        QMainWindow, QDialog { background: %(bg)s; }
        QLabel#brand { font-size: 25px; font-weight: 700; }
        QLabel#muted, QLabel#status { color: %(muted)s; }
        QLabel#connectionState { color: %(muted)s; }
        QLabel#connectionState[connected="true"] { color: %(success_text)s; font-weight: 600; }
        QLabel#section { font-size: 17px; font-weight: 700; }
        QLabel#metricValue { font-size: 28px; font-weight: 600; color: %(accent)s; }
        QLabel#resourceValue { font-size: 23px; font-weight: 600; color: %(text)s; }
        QLabel#badge { color: %(accent)s; background: %(hover)s;
                       border-radius: 6px; padding: 5px 10px; }
        QLabel#analysisElapsed { color: %(accent)s; background: %(hover)s;
            border: 1px solid %(border)s; border-radius: 6px; padding: 4px 8px;
            font-weight: 700; }
        QLabel#toolState { color: %(muted)s; background: %(field)s;
            border: 1px solid %(border)s; border-radius: 6px; padding: 4px 10px; }
        QLabel#toolState[selected="true"] { color: %(success_text)s;
            background: %(success_bg)s; border-color: %(success)s; }
        QFrame#card { background: %(panel)s; border: 1px solid %(border)s;
                       border-radius: 12px; }
        QFrame#navigation, QFrame#connectionBar { background: %(panel)s;
            border: 1px solid %(border)s; border-radius: 9px; }
        QScrollArea#pageScroll { background: transparent; border: none; }
        QScrollArea#analysisReport { background: %(panel)s; border: none; }
        QScrollArea#analysisReport > QWidget > QWidget { background: %(panel)s; }
        QFrame#reportSection { background: %(panel)s; border: 1px solid %(border)s;
            border-radius: 9px; }
        QToolButton#reportToggle { text-align: left; font-weight: 600;
            border: none; border-radius: 5px; padding: 5px 0; }
        QToolButton#reportToggle:hover { background: %(hover)s; }
        QLabel#reportTitle { font-size: 18px; font-weight: 700; }
        QFrame#reportHeader { border: none; border-radius: 6px; }
        QFrame#reportSection[tone="insufficient"] {
            background: %(insufficient_bg)s; border-color: %(insufficient_border)s; }
        QFrame#reportSection[tone="insufficient"] QFrame#reportHeader {
            background: transparent; }
        QFrame#reportSection[tone="insufficient"] QLabel,
        QFrame#reportSection[tone="insufficient"] QToolButton { color: #fff1f5; }
        QFrame#reportSection[tone="advice"] {
            background: %(advice_bg)s; border: 1px solid %(advice_border)s;
            border-left: 3px solid %(advice_border)s; }
        QFrame#reportSection[tone="advice"] QLabel,
        QFrame#reportSection[tone="advice"] QToolButton { color: %(advice_text)s; }
        QFrame#reportSection[tone="advice"] QToolButton#reportToggle:hover {
            background: %(advice_hover)s; }
        QFrame#reportWarning { background: %(warning_bg)s;
            border: 1px solid %(warning_border)s; border-radius: 9px; }
        QFrame#reportWarning QLabel { color: %(warning_text)s; }
        QLabel#warningIcon { border: 2px solid %(warning_border)s;
            border-radius: 13px; font-size: 18px; font-weight: 700; }
        QFrame#reportMetric { background: %(field)s; border-radius: 6px; }
        QFrame#briefPanel { background: %(panel)s; border: 1px solid %(border)s;
            border-radius: 9px; }
        QFrame#briefPanel QLabel { font-size: 12pt; }
        QLabel#briefMetrics { color: %(accent)s; font-weight: 700; }
        QLabel#briefHeading { font-size: 13pt; font-weight: 700; }
        QFrame#briefProblems { background: %(panel)s; border: none; }
        QFrame#briefFinding { background: %(antipattern_card_bg)s;
            border: 1px solid %(antipattern_border)s;
            border-radius: 6px; }
        QFrame#briefFinding[tone="insufficient"] {
            border-left: 3px solid %(antipattern_border)s; }
        QFrame#briefFinding QLabel, QFrame#briefFinding QToolButton {
            color: %(antipattern_text)s; }
        QFrame#briefFinding QToolButton#reportToggle:hover {
            background: %(antipattern_hover)s; }
        QFrame#briefFinding QLabel#reportTitle { font-size: 12pt; font-weight: 700; }
        QFrame#briefFinding QFrame#reportHeader { background: transparent; }
        QFrame#briefObservation { background: %(field)s;
            border: 1px solid %(border)s; border-radius: 7px; }
        QFrame#briefObservation QLabel, QFrame#briefObservation QToolButton {
            color: %(text)s; }
        QFrame#briefObservation QLabel#reportTitle {
            color: %(accent)s; font-weight: 700; }
        QFrame#briefCause { background: %(field)s; border: 1px solid %(border)s;
            border-radius: 7px; }
        QFrame#briefAdvice { background: %(advice_bg)s;
            border-left: 3px solid %(advice_border)s; border-radius: 4px; }
        QFrame#briefFinding QFrame#briefAdvice QLabel { color: %(advice_text)s; }
        QLabel#briefAdviceTitle { font-weight: 700; }
        QLabel#briefLocation, QLabel#briefFact { color: %(muted)s; }
        QLabel#structureSummary { color: %(muted)s; font-size: 14px; font-weight: 500; }
        QFrame#structureField { background: %(field)s; border: 1px solid %(border)s;
            border-radius: 7px; }
        QLabel#structureFieldName { font-weight: 700; }
        QLabel#structureType { color: %(accent)s; font-weight: 600; }
        QLabel#structureNull { color: %(muted)s; background: %(panel)s;
            border: 1px solid %(border)s; border-radius: 5px; padding: 3px 7px;
            font-size: 12px; font-weight: 600; }
        QLabel#structureNull[required="true"] { color: %(success_text)s;
            background: %(success_bg)s; border-color: %(success)s; }
        QLabel#reportMetricValue { color: %(accent)s; font-size: 20px; font-weight: 700; }
        QLabel#planMode { color: %(accent)s; background: %(hover)s;
            padding: 10px; border-radius: 6px; font-weight: 700; }
        QTextBrowser#reportSql { background: %(field)s; border: 1px solid %(border)s;
            border-radius: 6px; padding: 8px; }
        QLabel#reportCode { background: %(field)s; padding: 10px; border-radius: 6px; }
        QToolButton#metricInfo { color: %(accent)s; border: 1px solid %(border)s;
            border-radius: 10px; min-width: 20px; max-width: 20px;
            min-height: 20px; max-height: 20px; font-weight: 600; }
        QToolButton#metricInfo:hover { background: %(hover)s; border-color: %(accent)s; }
        QScrollArea#pageScroll > QWidget > QWidget { background: %(bg)s; }
        QPushButton#navButton { background: transparent; border: 1px solid transparent;
            font-weight: 400; padding: 10px 12px; }
        QPushButton#navButton:hover { background: %(hover)s; }
        QPushButton#navButton:checked { background: %(hover)s; border: 1px solid %(accent)s; }
        QPlainTextEdit, QListWidget, QTreeWidget, QLineEdit, QComboBox, QSpinBox {
            background: %(field)s; border: 1px solid %(border)s;
            border-radius: 7px; padding: 8px; selection-background-color: %(selection)s;
        }
        QPlainTextEdit:focus, QLineEdit:focus { border: 1px solid %(accent)s; }
        QTabWidget::pane { border: none; }
        QTabBar::tab { background: %(panel)s; color: %(muted)s;
            border-bottom: 2px solid %(border)s; padding: 8px 7px; }
        QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; }
        QTabBar::tab:hover { background: %(hover)s; }
        QPushButton { background: %(panel)s; border: 1px solid %(border)s;
                      border-radius: 7px; padding: 9px 14px; font-weight: 600; }
        QPushButton:hover { background: %(hover)s; border-color: %(accent)s; }
        QPushButton#sqlTimeout { text-align: left; background: %(field)s;
            padding: 6px 26px 6px 10px; }
        QPushButton#sqlTimeout:hover { background: %(hover)s; }
        QPushButton#sqlTimeout::menu-indicator { subcontrol-origin: padding;
            subcontrol-position: center right; right: 9px; }
        QPushButton#primary { background: %(button)s; color: white; border-color: %(button)s; }
        QPushButton#primary:hover { background: #426fd8; }
        QPushButton#collectButton { background: %(success)s; color: white;
            border-color: %(success)s; }
        QPushButton#collectButton:hover { background: %(success_hover)s; }
        QPushButton#collectButton:pressed { background: %(success_hover)s; }
        QPushButton:disabled, QPushButton#primary:disabled, QPushButton#collectButton:disabled {
            background: %(field)s; color: %(muted)s; border-color: %(border)s; }
        QHeaderView::section { background: %(panel)s; color: %(muted)s;
            border: none; border-bottom: 1px solid %(border)s; padding: 10px 8px; }
        QTreeWidget { outline: none; }
        QComboBox QAbstractItemView { background: %(panel)s; color: %(text)s;
            selection-background-color: %(selection)s; border: 1px solid %(border)s; }
        QMenu#sqlTimeoutMenu { background: %(panel)s; border: 1px solid %(border)s; padding: 4px; }
        QMenu#sqlTimeoutMenu::item { padding: 6px 14px; border-radius: 4px; }
        QMenu#sqlTimeoutMenu::item:selected { background: %(hover)s; }
        QScrollBar:vertical { background: %(field)s; width: 10px; margin: 0; }
        QScrollBar::handle:vertical { background: %(border)s; min-height: 28px; border-radius: 5px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        QListWidget { border: none; padding: 0; }
        QListWidget::item { padding: 10px 7px; border-bottom: 1px solid %(border)s; }
        QListWidget::item:selected { background: %(selection)s; color: %(text)s; }
        QListWidget::item:hover { background: %(hover)s; }
        QSplitter::handle { background: %(bg)s; }
        QToolTip { background: %(panel)s; color: %(text)s; border: 1px solid %(border)s; }
    """
        % c
    )
