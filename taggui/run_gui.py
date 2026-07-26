import logging
import os
import sys
import traceback
import warnings
from pathlib import Path

from PySide6.QtGui import QIcon, QImageReader
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from utils.app_info import PRODUCT_NAME, PRODUCT_TITLE
from utils.settings import get_settings
from utils.model_storage import (configure_huggingface_storage,
                                 get_default_models_directory)


def set_windows_app_identity():
    """Give Windows a stable taskbar identity instead of python.exe."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            'PAseer.LoRADatasetCaptioner.Beta02')
    except (AttributeError, OSError):
        pass


set_windows_app_identity()


def suppress_warnings(transformers_module):
    """Suppress all warnings when not in a development environment."""
    environment = os.getenv('TAGGUI_ENVIRONMENT')
    if environment == 'development':
        print('Running in development environment.')
        return
    logging.basicConfig(level=logging.ERROR)
    warnings.simplefilter('ignore')
    transformers_module.logging.set_verbosity_error()
    try:
        import auto_gptq
        auto_gptq_logger = logging.getLogger(auto_gptq.modeling._base.__name__)
        auto_gptq_logger.setLevel(logging.ERROR)
    except ImportError:
        pass


def select_models_directory() -> Path | None:
    settings = get_settings()
    configured_path = Path(settings.value(
        'models_directory_path', str(get_default_models_directory()), str))
    confirmed = settings.value(
        'models_directory_confirmed', False, type=bool)
    if confirmed and configured_path.is_dir():
        return configured_path.resolve()

    QMessageBox.information(
        None, f'{PRODUCT_NAME} · 模型目录 / Model Folder',
        '首次启动请选择模型存放文件夹。\n'
        '建议选择非系统盘且空间充足的位置；已有模型会被自动识别。\n\n'
        'Choose the model storage folder for first launch. Existing models '
        'in that folder will be detected automatically.')
    initial_directory = (configured_path if configured_path.is_dir()
                         else get_default_models_directory().parent)
    selected_directory = QFileDialog.getExistingDirectory(
        None, '选择模型存放文件夹 / Select model folder',
        str(initial_directory), QFileDialog.Option.ShowDirsOnly)
    if not selected_directory:
        return None
    selected_path = Path(selected_directory).resolve()
    settings.setValue('models_directory_path', str(selected_path))
    settings.setValue('models_directory_confirmed', True)
    settings.sync()
    return selected_path


def run_gui():
    app = QApplication([])
    # The application name is shown in the taskbar.
    app.setApplicationName(PRODUCT_NAME)
    # The application display name is shown in the title bar.
    app.setApplicationDisplayName(PRODUCT_TITLE)
    app.setStyle('Fusion')

    models_directory = select_models_directory()
    if models_directory is None:
        return 0
    configure_huggingface_storage(models_directory)

    # Hugging Face and the model widgets are imported only after the chosen
    # storage directory has been applied to the process environment.
    import transformers
    from utils.i18n import layout_direction
    from utils.theme import apply_theme
    from utils.utils import get_resource_path
    from widgets.main_window import ICON_PATH, MainWindow

    suppress_warnings(transformers)
    app.setWindowIcon(QIcon(str(get_resource_path(ICON_PATH))))
    app.setLayoutDirection(layout_direction())
    apply_theme(app)
    # Disable the allocation limit to allow loading large images.
    QImageReader.setAllocationLimit(0)
    main_window = MainWindow(app)
    main_window.show()
    return app.exec()


if __name__ == '__main__':
    # Prevent PyTorch from opening multiple windows when running inside a
    # PyInstaller bundle.
    if len(sys.argv) > 1 and 'compile_worker' in sys.argv[1]:
        import runpy

        sys.argv = sys.argv[1:]
        runpy.run_path(sys.argv[0], run_name='__main__')
        sys.exit(0)
    try:
        sys.exit(run_gui())
    except Exception as exception:
        error_message_box = QMessageBox()
        error_message_box.setWindowTitle('Error')
        error_message_box.setIcon(QMessageBox.Icon.Critical)
        error_message_box.setText(str(exception))
        error_message_box.setDetailedText(traceback.format_exc())
        error_message_box.exec()
        raise exception
