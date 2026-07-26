from PySide6.QtCore import QFile, QTextStream
from PySide6.QtWidgets import QApplication

from utils.settings import DEFAULT_SETTINGS, get_settings
from utils.utils import get_resource_path

THEME_FILES = {
    'dark': 'styles/paseer.qss',
    'light': 'styles/light.qss',
    'eye-care': 'styles/eye-care.qss',
    'colorblind': 'styles/colorblind.qss',
}


def apply_theme(app: QApplication):
    theme = get_settings().value('theme', DEFAULT_SETTINGS['theme'], str)
    theme_file = QFile(str(get_resource_path(
        THEME_FILES.get(theme, THEME_FILES['dark']))))
    if not theme_file.open(QFile.OpenModeFlag.ReadOnly
                           | QFile.OpenModeFlag.Text):
        return
    stream = QTextStream(theme_file)
    app.setStyleSheet(stream.readAll())
