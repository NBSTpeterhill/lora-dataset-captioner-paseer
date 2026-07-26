from pathlib import Path

from PySide6.QtCore import QKeyCombination, QModelIndex, QSize, QUrl, Qt, Slot
from PySide6.QtGui import (QAction, QCloseEvent, QDesktopServices, QIcon,
                           QFont, QKeySequence, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QMainWindow,
                               QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QLineEdit, QPushButton, QSplitter, QStackedWidget,
                               QVBoxLayout, QWidget)
from transformers import AutoTokenizer

from dialogs.batch_reorder_tags_dialog import BatchReorderTagsDialog
from dialogs.find_and_replace_dialog import FindAndReplaceDialog
from dialogs.settings_dialog import SettingsDialog
from models.image_list_model import ImageListModel
from models.image_tag_list_model import ImageTagListModel
from models.proxy_image_list_model import ProxyImageListModel
from models.tag_counter_model import TagCounterModel
from utils.app_info import (PRODUCT_TITLE, PRODUCT_VERSION, REPOSITORY_URL,
                            UPSTREAM_REPOSITORY_URL)
from utils.big_widgets import BigPushButton
from utils.image import Image
from utils.i18n import tr
from utils.key_press_forwarder import KeyPressForwarder
from utils.settings import DEFAULT_SETTINGS, get_settings, get_tag_separator
from utils.shortcut_remover import ShortcutRemover
from utils.utils import get_resource_path, pluralize
from widgets.all_tags_editor import AllTagsEditor
from widgets.auto_captioner import AutoCaptioner
from widgets.image_list import ImageList
from widgets.image_tags_editor import ImageTagsEditor
from widgets.image_viewer import ImageViewer

ICON_PATH = Path('images/icon.ico')
HELP_PATH = Path('HELP.md')
TOKENIZER_DIRECTORY_PATH = Path('clip-vit-base-patch32')


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication):
        super().__init__()
        self.setWindowTitle(PRODUCT_TITLE)
        self.app = app
        self.settings = get_settings()
        # The path of the currently loaded directory. This is set later when a
        # directory is loaded.
        self.directory_path = None
        image_list_image_width = self.settings.value(
            'image_list_image_width',
            defaultValue=DEFAULT_SETTINGS['image_list_image_width'], type=int)
        tag_separator = get_tag_separator()
        self.image_list_model = ImageListModel(image_list_image_width,
                                               tag_separator)
        tokenizer = AutoTokenizer.from_pretrained(
            get_resource_path(TOKENIZER_DIRECTORY_PATH))
        self.proxy_image_list_model = ProxyImageListModel(
            self.image_list_model, tokenizer, tag_separator)
        self.image_list_model.proxy_image_list_model = (
            self.proxy_image_list_model)
        self.tag_counter_model = TagCounterModel()
        self.image_tag_list_model = ImageTagListModel()

        # Load the ICO directly so Windows can choose its native 16-256 px
        # frame. Wrapping it in QPixmap would keep only the smallest frame and
        # make the taskbar icon look blurred or like a fallback application.
        self.setWindowIcon(QIcon(str(get_resource_path(ICON_PATH))))
        # Not setting this results in some ugly colors.
        self.setPalette(self.app.style().standardPalette())
        # The font size must be set before creating the widgets to ensure that
        # everything has the correct font size.
        self.set_font_size()
        self.image_viewer = ImageViewer(self.proxy_image_list_model)
        self.image_list = ImageList(self.proxy_image_list_model,
                                    tag_separator, image_list_image_width)
        self.image_tags_editor = ImageTagsEditor(
            self.proxy_image_list_model, self.tag_counter_model,
            self.image_tag_list_model, self.image_list, tokenizer,
            tag_separator)
        self.all_tags_editor = AllTagsEditor(self.tag_counter_model)
        self.tag_counter_model.all_tags_list = (self.all_tags_editor
                                                .all_tags_list)
        self.auto_captioner = AutoCaptioner(self.image_list_model,
                                            self.image_list)
        self.create_central_widget()
        self.auto_captioner.set_annotation_context_provider(
            self.get_annotation_context)
        self.setMinimumSize(1400, 820)
        self.resize(1840, 1060)
        # Disable some widgets until a directory is loaded.
        self.image_tags_editor.tag_input_box.setDisabled(True)
        self.auto_captioner.start_cancel_button.setDisabled(True)
        self.reload_directory_action = QAction(tr('Reload Directory'), parent=self)
        self.reload_directory_action.setDisabled(True)
        self.reload_image_button.setDisabled(True)
        self.undo_action = QAction(tr('Undo'), parent=self)
        self.redo_action = QAction(tr('Redo'), parent=self)
        self.toggle_image_list_action = QAction(tr('Images'), parent=self)
        self.toggle_image_tags_editor_action = QAction(tr('Image Tags'),
                                                       parent=self)
        self.toggle_all_tags_editor_action = QAction(tr('All Tags'), parent=self)
        self.toggle_auto_captioner_action = QAction(tr('Auto-Captioner'),
                                                    parent=self)
        self.create_menus()

        self.image_list_selection_model = (self.image_list.list_view
                                           .selectionModel())
        self.image_list_model.image_list_selection_model = (
            self.image_list_selection_model)
        self.connect_image_list_signals()
        self.connect_image_tags_editor_signals()
        self.connect_all_tags_editor_signals()
        self.connect_auto_captioner_signals()
        # Forward any unhandled image changing key presses to the image list.
        key_press_forwarder = KeyPressForwarder(
            parent=self, target=self.image_list.list_view,
            keys_to_forward=(Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp,
                             Qt.Key.Key_PageDown, Qt.Key.Key_Home,
                             Qt.Key.Key_End))
        self.installEventFilter(key_press_forwarder)
        # Remove the Ctrl+Z shortcut from text input boxes to prevent it from
        # conflicting with the undo action.
        ctrl_z = QKeyCombination(Qt.KeyboardModifier.ControlModifier,
                                 key=Qt.Key.Key_Z)
        ctrl_y = QKeyCombination(Qt.KeyboardModifier.ControlModifier,
                                 key=Qt.Key.Key_Y)
        shortcut_remover = ShortcutRemover(parent=self,
                                           shortcuts=(ctrl_z, ctrl_y))
        self.image_list.filter_line_edit.installEventFilter(shortcut_remover)
        self.image_tags_editor.tag_input_box.installEventFilter(
            shortcut_remover)
        self.all_tags_editor.filter_line_edit.installEventFilter(
            shortcut_remover)
        # Set keyboard shortcuts.
        focus_filter_images_box_shortcut = QShortcut(
            QKeySequence('Alt+F'), self)
        focus_filter_images_box_shortcut.activated.connect(
            self.image_list.raise_)
        focus_filter_images_box_shortcut.activated.connect(
            self.image_list.filter_line_edit.setFocus)
        focus_add_tag_box_shortcut = QShortcut(QKeySequence('Alt+A'), self)
        focus_add_tag_box_shortcut.activated.connect(
            self.image_tags_editor.raise_)
        focus_add_tag_box_shortcut.activated.connect(
            self.image_tags_editor.tag_input_box.setFocus)
        focus_image_tags_list_shortcut = QShortcut(QKeySequence('Alt+I'), self)
        focus_image_tags_list_shortcut.activated.connect(
            self.image_tags_editor.raise_)
        focus_image_tags_list_shortcut.activated.connect(
            self.image_tags_editor.image_tags_list.setFocus)
        focus_image_tags_list_shortcut.activated.connect(
            self.image_tags_editor.select_first_tag)
        focus_search_tags_box_shortcut = QShortcut(QKeySequence('Alt+S'), self)
        focus_search_tags_box_shortcut.activated.connect(
            self.all_tags_editor.raise_)
        focus_search_tags_box_shortcut.activated.connect(
            self.all_tags_editor.filter_line_edit.setFocus)
        focus_caption_button_shortcut = QShortcut(QKeySequence('Alt+C'), self)
        focus_caption_button_shortcut.activated.connect(
            self.auto_captioner.raise_)
        focus_caption_button_shortcut.activated.connect(
            self.auto_captioner.start_cancel_button.setFocus)
        go_to_previous_image_shortcut = QShortcut(QKeySequence('Ctrl+Up'),
                                                  self)
        go_to_previous_image_shortcut.activated.connect(
            self.image_list.go_to_previous_image)
        go_to_next_image_shortcut = QShortcut(QKeySequence('Ctrl+Down'), self)
        go_to_next_image_shortcut.activated.connect(
            self.image_list.go_to_next_image)
        jump_to_first_untagged_image_shortcut = QShortcut(
            QKeySequence('Ctrl+J'), self)
        jump_to_first_untagged_image_shortcut.activated.connect(
            self.image_list.jump_to_first_untagged_image)
        self.restore()
        self.image_tags_editor.tag_input_box.setFocus()

    def closeEvent(self, event: QCloseEvent):
        """Save the window geometry and state before closing."""
        self.settings.setValue('geometry', self.saveGeometry())
        self.settings.setValue('window_state', self.saveState())
        super().closeEvent(event)

    def set_font_size(self):
        # Prefer familiar system fonts without redistributing font files.
        font = QFont()
        font.setFamilies(['Times New Roman', 'STKaiti', '华文楷体',
                          'Microsoft YaHei UI', 'Segoe UI'])
        font_size = self.settings.value(
            'font_size', defaultValue=DEFAULT_SETTINGS['font_size'], type=int)
        font.setPointSize(font_size)
        self.app.setFont(font)

    def create_central_widget(self):
        root = QWidget()
        root.setObjectName('workspaceRoot')
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(14, 10, 14, 14)
        root_layout.setSpacing(10)

        brand_bar = QFrame()
        brand_bar.setObjectName('brandBar')
        brand_layout = QHBoxLayout(brand_bar)
        brand_layout.setContentsMargins(16, 8, 18, 8)
        logo_label = QLabel()
        logo_label.setPixmap(QPixmap(get_resource_path(
            Path('images/paseer-logo.svg'))).scaled(
                44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        wordmark = QLabel('LoRA Dataset Captioner')
        wordmark.setObjectName('wordmark')
        wordmark.setFont(QFont('Times New Roman', 18, QFont.Weight.Bold))
        subtitle = QLabel(
            f'PAseer · {PRODUCT_VERSION} · {tr("Visual Annotation Studio")}')
        subtitle.setObjectName('brandSubtitle')
        status = QLabel('●  LOCAL AI')
        status.setObjectName('localStatus')
        brand_layout.addWidget(logo_label)
        brand_layout.addWidget(wordmark)
        brand_layout.addSpacing(8)
        brand_layout.addWidget(subtitle)
        brand_layout.addStretch()
        brand_layout.addWidget(status)
        root_layout.addWidget(brand_bar)

        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.workspace_splitter.setObjectName('workspaceSplitter')

        left_splitter = QSplitter(Qt.Orientation.Vertical)
        left_splitter.setObjectName('leftColumn')
        left_splitter.setMinimumWidth(540)
        self.image_stack = QStackedWidget()
        self.image_stack.setObjectName('imageStage')
        # Put the button inside a widget so that it will not fill up the entire
        # space.
        load_directory_widget = QWidget()
        load_directory_widget.setObjectName('emptyState')
        empty_layout = QVBoxLayout(load_directory_widget)
        empty_logo = QLabel()
        empty_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_logo.setPixmap(QPixmap(get_resource_path(
            Path('images/paseer-logo.svg'))).scaled(
                210, 210, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        empty_title = QLabel(tr('See more complete meaning in every image'))
        empty_title.setObjectName('emptyTitle')
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        load_directory_button = BigPushButton(tr('Load image directory'))
        load_directory_button.setObjectName('primaryButton')
        load_directory_button.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/folder-open.svg')))))
        load_directory_button.setIconSize(QSize(26, 26))
        load_directory_button.setMaximumWidth(320)
        load_directory_button.clicked.connect(self.select_and_load_directory)
        empty_layout.addStretch()
        empty_layout.addWidget(empty_logo)
        empty_layout.addWidget(empty_title)
        empty_layout.addSpacing(22)
        empty_layout.addWidget(load_directory_button,
                               alignment=Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch()
        self.image_stack.addWidget(load_directory_widget)
        self.image_stack.addWidget(self.image_viewer)
        image_panel = QWidget()
        image_panel.setObjectName('imagePanel')
        image_panel_layout = QVBoxLayout(image_panel)
        image_panel_layout.setContentsMargins(0, 0, 0, 0)
        image_panel_layout.setSpacing(8)
        image_toolbar = QHBoxLayout()
        self.load_image_button = QPushButton(tr('Load folder'))
        self.load_image_button.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/folder-open.svg')))))
        self.reload_image_button = QPushButton(tr('Reload image'))
        self.reload_image_button.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/refresh.svg')))))
        trigger_word_label = QLabel(tr('Trigger word'))
        self.trigger_word_line_edit = QLineEdit()
        self.trigger_word_line_edit.setObjectName('triggerWordInput')
        self.trigger_word_line_edit.setPlaceholderText(tr(
            'Optional: any custom trigger word'))
        self.trigger_word_line_edit.setToolTip(tr(
            'The trigger word is entirely user-defined. It may be a name, original token, or any other text.'))
        self.trigger_word_line_edit.setClearButtonEnabled(True)
        self.trigger_word_line_edit.setMinimumWidth(150)
        self.trigger_word_line_edit.setMaximumWidth(280)
        self.trigger_type_combo_box = QComboBox()
        self.trigger_type_combo_box.setObjectName('triggerTypeComboBox')
        self.trigger_type_combo_box.addItem(tr('Auto infer'), 'auto')
        self.trigger_type_combo_box.addItem(tr('Character'), 'character')
        self.trigger_type_combo_box.addItem(tr('Art style'), 'style')
        self.trigger_type_combo_box.addItem(tr('Object'), 'object')
        self.trigger_type_combo_box.addItem(tr('Background'), 'background')
        self.trigger_type_combo_box.setMaximumWidth(145)
        self.load_image_button.clicked.connect(self.select_and_load_directory)
        self.reload_image_button.clicked.connect(self.reload_image)
        image_toolbar.addWidget(self.load_image_button)
        image_toolbar.addWidget(self.reload_image_button)
        image_toolbar.addSpacing(8)
        image_toolbar.addWidget(trigger_word_label)
        image_toolbar.addWidget(self.trigger_word_line_edit, stretch=1)
        image_toolbar.addWidget(self.trigger_type_combo_box)
        image_toolbar.addStretch()
        image_panel_layout.addLayout(image_toolbar)
        image_panel_layout.addWidget(self.image_stack, stretch=1)
        left_splitter.addWidget(image_panel)
        left_splitter.addWidget(self.image_list)
        left_splitter.setStretchFactor(0, 3)
        left_splitter.setStretchFactor(1, 2)
        left_splitter.setSizes([620, 370])

        middle_splitter = QSplitter(Qt.Orientation.Vertical)
        middle_splitter.setObjectName('middleColumn')
        middle_splitter.setMinimumWidth(470)
        middle_splitter.addWidget(self.image_tags_editor)
        middle_splitter.addWidget(self.all_tags_editor)
        middle_splitter.setStretchFactor(0, 3)
        middle_splitter.setStretchFactor(1, 2)
        middle_splitter.setSizes([570, 420])

        self.workspace_splitter.addWidget(left_splitter)
        self.workspace_splitter.addWidget(middle_splitter)
        self.workspace_splitter.addWidget(self.auto_captioner)
        self.auto_captioner.setMinimumWidth(440)
        self.workspace_splitter.setStretchFactor(0, 5)
        self.workspace_splitter.setStretchFactor(1, 3)
        self.workspace_splitter.setStretchFactor(2, 3)
        self.workspace_splitter.setSizes([700, 560, 520])
        root_layout.addWidget(self.workspace_splitter, stretch=1)
        self.setCentralWidget(root)

    def get_annotation_context(self) -> dict:
        return {
            'trigger_word': self.trigger_word_line_edit.text().strip(),
            'annotation_type': self.trigger_type_combo_box.currentData(),
            'attributes': '',
        }

    @Slot(str)
    def set_confirmed_annotation_type(self, annotation_type: str):
        index = self.trigger_type_combo_box.findData(annotation_type)
        if index >= 0:
            self.trigger_type_combo_box.setCurrentIndex(index)

    def load_directory(self, path: Path, select_index: int = 0,
                       save_path_to_settings: bool = False):
        self.directory_path = path.resolve()
        if save_path_to_settings:
            self.settings.setValue('directory_path', str(self.directory_path))
        self.setWindowTitle(f'{path.name} - {PRODUCT_TITLE}')
        self.image_list_model.load_directory(path)
        self.image_list.filter_line_edit.clear()
        self.all_tags_editor.filter_line_edit.clear()
        # Clear the current index first to make sure that the `currentChanged`
        # signal is emitted even if the image at the index is already selected.
        self.image_list_selection_model.clearCurrentIndex()
        self.image_list.list_view.setCurrentIndex(
            self.proxy_image_list_model.index(select_index, 0))
        self.image_stack.setCurrentWidget(self.image_viewer)
        self.reload_directory_action.setDisabled(False)
        self.reload_image_button.setDisabled(False)
        self.image_tags_editor.tag_input_box.setDisabled(False)
        self.auto_captioner.start_cancel_button.setDisabled(False)

    @Slot()
    def select_and_load_directory(self):
        initial_directory = (str(self.directory_path)
                             if self.directory_path else '')
        load_directory_path = QFileDialog.getExistingDirectory(
            parent=self, caption='Select directory to load images from',
            dir=initial_directory)
        if not load_directory_path:
            return
        self.load_directory(Path(load_directory_path),
                            save_path_to_settings=True)

    @Slot()
    def select_and_load_image(self):
        initial_directory = str(self.directory_path or '')
        formats = self.settings.value(
            'image_list_file_formats',
            defaultValue=DEFAULT_SETTINGS['image_list_file_formats'], type=str)
        patterns = ' '.join(
            f'*.{suffix.strip().lstrip(".")}' for suffix in formats.split(','))
        image_path, _ = QFileDialog.getOpenFileName(
            self, tr('Load image'), initial_directory,
            f'Images ({patterns});;All files (*)')
        if not image_path:
            return
        image_path = Path(image_path).resolve()
        self.load_directory(image_path.parent, save_path_to_settings=True)
        for row, image in enumerate(self.image_list_model.images):
            if image.path.resolve() == image_path:
                source_index = self.image_list_model.index(row, 0)
                proxy_index = self.proxy_image_list_model.mapFromSource(
                    source_index)
                self.image_list.list_view.setCurrentIndex(proxy_index)
                break

    @Slot()
    def reload_image(self):
        current_index = self.image_list.list_view.currentIndex()
        if not current_index.isValid():
            return
        image = self.proxy_image_list_model.data(
            current_index, Qt.ItemDataRole.UserRole)
        image.thumbnail = None
        self.image_viewer.image_label.load_image(image.path)
        source_index = self.proxy_image_list_model.mapToSource(current_index)
        self.image_list_model.dataChanged.emit(source_index, source_index)
        self.image_list.list_view.viewport().update()

    @Slot()
    def reload_directory(self):
        # Save the filter text and the index of the selected image to restore
        # them after reloading the directory.
        filter_text = self.image_list.filter_line_edit.text()
        select_index_key = ('image_index'
                            if self.proxy_image_list_model.filter is None
                            else 'filtered_image_index')
        select_index = self.settings.value(select_index_key, type=int) or 0
        self.load_directory(self.directory_path)
        self.image_list.filter_line_edit.setText(filter_text)
        # If the selected image index is out of bounds due to images being
        # deleted, select the last image.
        if select_index >= self.proxy_image_list_model.rowCount():
            select_index = self.proxy_image_list_model.rowCount() - 1
        self.image_list.list_view.setCurrentIndex(
            self.proxy_image_list_model.index(select_index, 0))

    @Slot()
    def show_settings_dialog(self):
        settings_dialog = SettingsDialog(parent=self)
        settings_dialog.exec()

    @Slot()
    def show_find_and_replace_dialog(self):
        find_and_replace_dialog = FindAndReplaceDialog(
            parent=self, image_list_model=self.image_list_model)
        find_and_replace_dialog.exec()

    @Slot()
    def show_batch_reorder_tags_dialog(self):
        batch_reorder_tags_dialog = BatchReorderTagsDialog(
            parent=self, image_list_model=self.image_list_model,
            tag_counter_model=self.tag_counter_model)
        batch_reorder_tags_dialog.exec()

    @Slot()
    def remove_duplicate_tags(self):
        removed_tag_count = self.image_list_model.remove_duplicate_tags()
        message_box = QMessageBox()
        message_box.setWindowTitle('Remove Duplicate Tags')
        message_box.setIcon(QMessageBox.Icon.Information)
        if not removed_tag_count:
            text = 'No duplicate tags were found.'
        else:
            text = (f'Removed {removed_tag_count} duplicate '
                    f'{pluralize("tag", removed_tag_count)}.')
        message_box.setText(text)
        message_box.exec()

    @Slot()
    def remove_empty_tags(self):
        removed_tag_count = self.image_list_model.remove_empty_tags()
        message_box = QMessageBox()
        message_box.setWindowTitle('Remove Empty Tags')
        message_box.setIcon(QMessageBox.Icon.Information)
        if not removed_tag_count:
            text = 'No empty tags were found.'
        else:
            text = (f'Removed {removed_tag_count} empty '
                    f'{pluralize("tag", removed_tag_count)}.')
        message_box.setText(text)
        message_box.exec()

    def create_menus(self):
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu(tr('File'))
        load_directory_action = QAction(tr('Load Directory...'), parent=self)
        load_directory_action.setShortcut(QKeySequence('Ctrl+L'))
        load_directory_action.triggered.connect(self.select_and_load_directory)
        file_menu.addAction(load_directory_action)
        self.reload_directory_action.setShortcuts(
            [QKeySequence('Ctrl+Shift+L'), QKeySequence('F5')])
        self.reload_directory_action.triggered.connect(self.reload_directory)
        file_menu.addAction(self.reload_directory_action)
        settings_action = QAction(tr('Settings...'), parent=self)
        settings_action.setShortcut(QKeySequence('Ctrl+Alt+S'))
        settings_action.triggered.connect(self.show_settings_dialog)
        file_menu.addAction(settings_action)
        exit_action = QAction(tr('Exit'), parent=self)
        exit_action.setShortcut(QKeySequence('Ctrl+W'))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        edit_menu = menu_bar.addMenu(tr('Edit'))
        self.undo_action.setShortcut(QKeySequence('Ctrl+Z'))
        self.undo_action.triggered.connect(self.image_list_model.undo)
        self.undo_action.setDisabled(True)
        edit_menu.addAction(self.undo_action)
        self.redo_action.setShortcut(QKeySequence('Ctrl+Y'))
        self.redo_action.triggered.connect(self.image_list_model.redo)
        self.redo_action.setDisabled(True)
        edit_menu.addAction(self.redo_action)
        find_and_replace_action = QAction(tr('Find and Replace...'), parent=self)
        find_and_replace_action.setShortcut(QKeySequence('Ctrl+R'))
        find_and_replace_action.triggered.connect(
            self.show_find_and_replace_dialog)
        edit_menu.addAction(find_and_replace_action)
        batch_reorder_tags_action = QAction(tr('Batch Reorder Tags...'),
                                            parent=self)
        batch_reorder_tags_action.setShortcut(QKeySequence('Ctrl+B'))
        batch_reorder_tags_action.triggered.connect(
            self.show_batch_reorder_tags_dialog)
        edit_menu.addAction(batch_reorder_tags_action)
        remove_duplicate_tags_action = QAction(tr('Remove Duplicate Tags'),
                                               parent=self)
        remove_duplicate_tags_action.setShortcut(QKeySequence('Ctrl+D'))
        remove_duplicate_tags_action.triggered.connect(
            self.remove_duplicate_tags)
        edit_menu.addAction(remove_duplicate_tags_action)
        remove_empty_tags_action = QAction(tr('Remove Empty Tags'), parent=self)
        remove_empty_tags_action.setShortcut(QKeySequence('Ctrl+E'))
        remove_empty_tags_action.triggered.connect(
            self.remove_empty_tags)
        edit_menu.addAction(remove_empty_tags_action)

        view_menu = menu_bar.addMenu(tr('View'))
        self.toggle_image_list_action.setCheckable(True)
        self.toggle_image_tags_editor_action.setCheckable(True)
        self.toggle_all_tags_editor_action.setCheckable(True)
        self.toggle_auto_captioner_action.setCheckable(True)
        self.toggle_image_list_action.triggered.connect(
            lambda is_checked: self.image_list.setVisible(is_checked))
        self.toggle_image_tags_editor_action.triggered.connect(
            lambda is_checked: self.image_tags_editor.setVisible(is_checked))
        self.toggle_all_tags_editor_action.triggered.connect(
            lambda is_checked: self.all_tags_editor.setVisible(is_checked))
        self.toggle_auto_captioner_action.triggered.connect(
            lambda is_checked: self.auto_captioner.setVisible(is_checked))
        view_menu.addAction(self.toggle_image_list_action)
        view_menu.addAction(self.toggle_image_tags_editor_action)
        view_menu.addAction(self.toggle_all_tags_editor_action)
        view_menu.addAction(self.toggle_auto_captioner_action)

        help_menu = menu_bar.addMenu(tr('Help'))
        user_guide_action = QAction(tr('User Guide (English / 中文)'), parent=self)
        user_guide_action.triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(get_resource_path(HELP_PATH)))))
        original_github_action = QAction(tr('Original TagGUI on GitHub'), parent=self)
        original_github_action.triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl(UPSTREAM_REPOSITORY_URL)))
        paseer_github_action = QAction(tr('Project on GitHub'), parent=self)
        paseer_github_action.triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl(REPOSITORY_URL)))
        help_menu.addAction(user_guide_action)
        help_menu.addSeparator()
        help_menu.addAction(original_github_action)
        help_menu.addAction(paseer_github_action)

    @Slot()
    def update_undo_and_redo_actions(self):
        if self.image_list_model.undo_stack:
            undo_action_name = self.image_list_model.undo_stack[-1].action_name
            self.undo_action.setText(f'Undo "{undo_action_name}"')
            self.undo_action.setDisabled(False)
        else:
            self.undo_action.setText('Undo')
            self.undo_action.setDisabled(True)
        if self.image_list_model.redo_stack:
            redo_action_name = self.image_list_model.redo_stack[-1].action_name
            self.redo_action.setText(f'Redo "{redo_action_name}"')
            self.redo_action.setDisabled(False)
        else:
            self.redo_action.setText('Redo')
            self.redo_action.setDisabled(True)

    @Slot()
    def set_image_list_filter(self):
        filter_ = self.image_list.filter_line_edit.parse_filter_text()
        self.proxy_image_list_model.filter = filter_
        # Apply the new filter.
        self.proxy_image_list_model.invalidateFilter()
        if filter_ is None:
            all_tags_list_selection_model = (self.all_tags_editor
                                             .all_tags_list.selectionModel())
            all_tags_list_selection_model.clearSelection()
            # Clear the current index.
            self.all_tags_editor.all_tags_list.setCurrentIndex(QModelIndex())
            # Select the previously selected image in the unfiltered image
            # list.
            select_index = self.settings.value('image_index', type=int) or 0
            self.image_list.list_view.setCurrentIndex(
                self.proxy_image_list_model.index(select_index, 0))
        else:
            # Select the first image.
            self.image_list.list_view.setCurrentIndex(
                self.proxy_image_list_model.index(0, 0))

    @Slot()
    def save_image_index(self, proxy_image_index: QModelIndex):
        """Save the index of the currently selected image."""
        settings_key = ('image_index'
                        if self.proxy_image_list_model.filter is None
                        else 'filtered_image_index')
        self.settings.setValue(settings_key, proxy_image_index.row())

    def connect_image_list_signals(self):
        self.image_list.filter_line_edit.textChanged.connect(
            self.set_image_list_filter)
        self.image_list_selection_model.currentChanged.connect(
            self.save_image_index)
        self.image_list_selection_model.currentChanged.connect(
            self.image_list.update_image_index_label)
        self.image_list_selection_model.currentChanged.connect(
            self.image_viewer.load_image)
        self.image_list_selection_model.currentChanged.connect(
            self.image_tags_editor.load_image_tags)
        self.image_list_model.modelReset.connect(
            lambda: self.tag_counter_model.count_tags(
                self.image_list_model.images))
        self.image_list_model.dataChanged.connect(
            lambda: self.tag_counter_model.count_tags(
                self.image_list_model.images))
        self.image_list_model.dataChanged.connect(
            self.image_tags_editor.reload_image_tags_if_changed)
        self.image_list_model.update_undo_and_redo_actions_requested.connect(
            self.update_undo_and_redo_actions)
        # Rows are inserted or removed from the proxy image list model when the
        # filter is changed.
        self.proxy_image_list_model.rowsInserted.connect(
            lambda: self.image_list.update_image_index_label(
                self.image_list.list_view.currentIndex()))
        self.proxy_image_list_model.rowsRemoved.connect(
            lambda: self.image_list.update_image_index_label(
                self.image_list.list_view.currentIndex()))
        self.image_list.list_view.directory_reload_requested.connect(
            self.reload_directory)
        self.image_list.list_view.tags_paste_requested.connect(
            self.image_list_model.add_tags)
        # Connecting the signal directly without `isVisible()` causes the menu
        # item to be unchecked when the widget is an inactive tab.
        self.image_list.visibilityChanged.connect(
            lambda: self.toggle_image_list_action.setChecked(
                self.image_list.isVisible()))

    @Slot()
    def update_image_tags(self):
        image_index = self.image_tags_editor.image_index
        image: Image = self.image_list_model.data(image_index,
                                                  Qt.ItemDataRole.UserRole)
        old_tags = image.tags
        new_tags = self.image_tag_list_model.stringList()
        if old_tags == new_tags:
            return
        old_tags_count = len(old_tags)
        new_tags_count = len(new_tags)
        if new_tags_count > old_tags_count:
            self.image_list_model.add_to_undo_stack(
                action_name='Add Tag', should_ask_for_confirmation=False)
        elif new_tags_count == old_tags_count:
            if set(new_tags) == set(old_tags):
                self.image_list_model.add_to_undo_stack(
                    action_name='Reorder Tags',
                    should_ask_for_confirmation=False)
            else:
                self.image_list_model.add_to_undo_stack(
                    action_name='Rename Tag',
                    should_ask_for_confirmation=False)
        elif old_tags_count - new_tags_count == 1:
            self.image_list_model.add_to_undo_stack(
                action_name='Delete Tag', should_ask_for_confirmation=False)
        else:
            self.image_list_model.add_to_undo_stack(
                action_name='Delete Tags', should_ask_for_confirmation=False)
        self.image_list_model.update_image_tags(image_index, new_tags)

    def connect_image_tags_editor_signals(self):
        # `rowsInserted` does not have to be connected because `dataChanged`
        # is emitted when a tag is added.
        self.image_tag_list_model.modelReset.connect(self.update_image_tags)
        self.image_tag_list_model.dataChanged.connect(self.update_image_tags)
        self.image_tag_list_model.rowsMoved.connect(self.update_image_tags)
        self.image_tags_editor.visibilityChanged.connect(
            lambda: self.toggle_image_tags_editor_action.setChecked(
                self.image_tags_editor.isVisible()))
        self.image_tags_editor.tag_input_box.tags_addition_requested.connect(
            self.image_list_model.add_tags)

    @Slot()
    def set_image_list_filter_text(self, selected_tag: str):
        """
        Construct and set the image list filter text from the selected tag in
        the all tags list.
        """
        escaped_selected_tag = (selected_tag.replace('\\', '\\\\')
                                .replace('"', r'\"').replace("'", r"\'"))
        self.image_list.filter_line_edit.setText(
            f'tag:"{escaped_selected_tag}"')

    @Slot(str)
    def add_tag_to_selected_images(self, tag: str):
        selected_image_indices = self.image_list.get_selected_image_indices()
        self.image_list_model.add_tags([tag], selected_image_indices)
        self.image_tags_editor.select_last_tag()

    def connect_all_tags_editor_signals(self):
        self.all_tags_editor.clear_filter_button.clicked.connect(
            self.image_list.filter_line_edit.clear)
        self.tag_counter_model.tags_renaming_requested.connect(
            self.image_list_model.rename_tags)
        self.tag_counter_model.tags_renaming_requested.connect(
            self.image_list.filter_line_edit.clear)
        self.all_tags_editor.all_tags_list.image_list_filter_requested.connect(
            self.set_image_list_filter_text)
        self.all_tags_editor.all_tags_list.tag_addition_requested.connect(
            self.add_tag_to_selected_images)
        self.all_tags_editor.all_tags_list.tags_deletion_requested.connect(
            self.image_list_model.delete_tags)
        self.all_tags_editor.all_tags_list.tags_deletion_requested.connect(
            self.image_list.filter_line_edit.clear)
        self.all_tags_editor.visibilityChanged.connect(
            lambda: self.toggle_all_tags_editor_action.setChecked(
                self.all_tags_editor.isVisible()))

    def connect_auto_captioner_signals(self):
        self.auto_captioner.annotation_type_confirmed.connect(
            self.set_confirmed_annotation_type)
        self.auto_captioner.caption_generated.connect(
            lambda image_index, _, tags:
            self.image_list_model.update_image_tags(image_index, tags))
        self.auto_captioner.caption_generated.connect(
            lambda image_index, *_:
            self.image_tags_editor.reload_image_tags_if_changed(image_index,
                                                                image_index))
        self.auto_captioner.visibilityChanged.connect(
            lambda: self.toggle_auto_captioner_action.setChecked(
                self.auto_captioner.isVisible()))

    def restore(self):
        layout_version = 2
        saved_layout_version = self.settings.value(
            'layout_version', 0, type=int)
        # Old TagGUI dock geometry is incompatible with the three-column UI.
        if (saved_layout_version == layout_version
                and self.settings.contains('geometry')):
            self.restoreGeometry(self.settings.value('geometry', type=bytes))
        else:
            self.resize(1840, 1060)
            self.settings.setValue('layout_version', layout_version)
        # Get the last index of the last selected image.
        if self.settings.contains('image_index'):
            image_index = self.settings.value('image_index', type=int)
        else:
            image_index = 0
        # Load the last loaded directory.
        if self.settings.contains('directory_path'):
            directory_path = Path(self.settings.value('directory_path',
                                                      type=str))
            if directory_path.is_dir():
                self.load_directory(directory_path, select_index=image_index)
