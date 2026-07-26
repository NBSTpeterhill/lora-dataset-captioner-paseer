import gc
import re
import sys
from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt, Signal, Slot
from PySide6.QtGui import QFont, QFontMetrics, QIcon, QPixmap, QTextCursor
from PySide6.QtWidgets import (QAbstractScrollArea, QDockWidget, QFormLayout,
                               QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

from auto_captioning.captioning_thread import CaptioningThread
from auto_captioning.annotation_context import (
    DatasetReviewResult, add_annotation_guidance, cleanup_review_cache)
from auto_captioning.dataset_review_thread import DatasetReviewThread
from auto_captioning.models_list import (JOYCAPTION_MODELS, QWEN_MODELS,
                                         get_installed_model_ids)
from dialogs.caption_multiple_images_dialog import CaptionMultipleImagesDialog
from dialogs.dataset_review_dialog import DatasetReviewDialog
from models.image_list_model import ImageListModel
from utils.big_widgets import TallPushButton
from utils.enums import CaptionDevice, CaptionPosition
from utils.gpu import (format_gpu_memory_note, get_gpu_memory_info,
                       get_safe_qwen_model_id, qwen_model_fits)
from utils.i18n import tr
from utils.settings import DEFAULT_SETTINGS, get_settings, get_tag_separator
from utils.settings_widgets import (FocusedScrollSettingsComboBox,
                                    FocusedScrollSettingsSpinBox,
                                    SettingsBigCheckBox,
                                    SettingsPlainTextEdit)
from utils.utils import get_resource_path, pluralize
from widgets.image_list import ImageList


JOYCAPTION_PROMPT = (
    'Create a detailed comma-separated booru tag list for this image. '
    'Prioritize characters, appearance, clothing, pose, expression, camera '
    'angle, background, lighting, and visual style. Output lowercase English '
    'tags only, without sentences or explanations.'
)
QWEN_PROMPT = (
    '用一段简洁、准确、客观的中文自然语言描述这张图片。'
    '说明主体、外观、动作、环境、构图和视觉风格；'
    '不要使用标签列表，不要猜测图中无法确认的信息。'
)

ANSI_ESCAPE_RE = re.compile(
    r'\x1b(?:\[[0-?]*[ -/]*[@-~]|[@-_])')
ANSI_CURSOR_UP_RE = re.compile(r'\x1b\[[0-9;]*A')
TERMINAL_CONTROL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def sanitize_console_output(text: str) -> tuple[str, bool]:
    """Convert terminal-style progress output into text suitable for Qt."""
    replace_previous_line = ('\r' in text
                             or ANSI_CURSOR_UP_RE.search(text) is not None)
    text = ANSI_ESCAPE_RE.sub('', text)
    # tqdm refreshes a line by writing carriage returns. Keep only the newest
    # version instead of filling the UI console with every intermediate state.
    if '\r' in text:
        text = text.rsplit('\r', 1)[-1]
    text = text.replace('\b', '')
    text = TERMINAL_CONTROL_RE.sub('', text)
    return text.strip(), replace_previous_line


def set_text_edit_height(text_edit: QPlainTextEdit, line_count: int):
    document = text_edit.document()
    font_metrics = QFontMetrics(document.defaultFont())
    margins = text_edit.contentsMargins()
    height = int(font_metrics.lineSpacing() * line_count
                 + margins.top() + margins.bottom()
                 + document.documentMargin() * 2
                 + text_edit.frameWidth() * 2)
    text_edit.setFixedHeight(height)


class HorizontalLine(QFrame):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFrameShadow(QFrame.Shadow.Raised)


class CaptionSettingsForm(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.gpu_memory_info = get_gpu_memory_info()
        self.safe_qwen_model_id = get_safe_qwen_model_id(
            self.gpu_memory_info.max_vram_gb)
        try:
            import bitsandbytes  # noqa: F401
            self.is_bitsandbytes_available = True
        except (ImportError, RuntimeError):
            self.is_bitsandbytes_available = False

        model_form = QFormLayout()
        model_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        model_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.joycaption_check_box = SettingsBigCheckBox(
            key='enable_joycaption', default=True,
            text=tr('JoyCaption (anime / booru tags)'))
        self.qwen_check_box = SettingsBigCheckBox(
            key='enable_qwen3_vl', default=True,
            text=tr('Qwen3-VL (Chinese natural language)'))
        self.dataset_review_check_box = SettingsBigCheckBox(
            key='enable_dataset_review', default=True,
            text=tr('5-image dataset commonality review'))
        self.advanced_subject_guidance_check_box = SettingsBigCheckBox(
            key='enable_advanced_subject_guidance', default=False,
            text=tr('Advanced subject attribute guidance'))
        self.qwen_model_combo_box = FocusedScrollSettingsComboBox(
            key='qwen_model_id', default=self.safe_qwen_model_id)
        self.qwen_model_combo_box.addItems(QWEN_MODELS)
        if not qwen_model_fits(
                self.qwen_model_combo_box.currentText(),
                self.gpu_memory_info.max_vram_gb):
            self.qwen_model_combo_box.setCurrentText(self.safe_qwen_model_id)
        self.qwen_model_combo_box.currentTextChanged.connect(
            self.enforce_safe_qwen_model)
        self.joycaption_model_combo_box = FocusedScrollSettingsComboBox(
            key='joycaption_model_id', default=JOYCAPTION_MODELS[0])
        self.joycaption_model_combo_box.addItems(JOYCAPTION_MODELS)

        models_directory = Path(self.settings.value(
            'models_directory_path',
            defaultValue=DEFAULT_SETTINGS['models_directory_path'], type=str))
        self.installed_model_ids = get_installed_model_ids(models_directory)
        installed_joy_models = [model_id for model_id in JOYCAPTION_MODELS
                                if model_id in self.installed_model_ids]
        installed_qwen_models = [model_id for model_id in QWEN_MODELS
                                 if model_id in self.installed_model_ids
                                 and qwen_model_fits(
                                     model_id,
                                     self.gpu_memory_info.max_vram_gb)]
        if (installed_joy_models
                and self.joycaption_model_combo_box.currentText()
                not in installed_joy_models):
            self.joycaption_model_combo_box.setCurrentText(
                installed_joy_models[0])
        if (installed_qwen_models
                and self.qwen_model_combo_box.currentText()
                not in installed_qwen_models):
            self.qwen_model_combo_box.setCurrentText(
                installed_qwen_models[-1])

        self.joycaption_prompt_text_edit = SettingsPlainTextEdit(
            key='joycaption_prompt', default=JOYCAPTION_PROMPT)
        self.qwen_prompt_text_edit = SettingsPlainTextEdit(
            key='qwen_prompt', default=QWEN_PROMPT)
        set_text_edit_height(self.joycaption_prompt_text_edit, 4)
        set_text_edit_height(self.qwen_prompt_text_edit, 5)

        self.caption_position_combo_box = FocusedScrollSettingsComboBox(
            key='dual_caption_position',
            default=CaptionPosition.OVERWRITE_ALL_TAGS)
        self.caption_position_combo_box.addItems(list(CaptionPosition))
        self.device_combo_box = FocusedScrollSettingsComboBox(
            key='caption_device', default=CaptionDevice.GPU)
        self.device_combo_box.addItems(list(CaptionDevice))

        self.load_in_4_bit_check_box = SettingsBigCheckBox(
            key='load_in_4_bit', default=True,
            text=tr('4-bit quantization (saves VRAM)'))
        if not self.is_bitsandbytes_available:
            self.load_in_4_bit_check_box.setChecked(False)
            self.load_in_4_bit_check_box.setEnabled(False)

        self.joy_max_tokens_spin_box = FocusedScrollSettingsSpinBox(
            key='joy_max_new_tokens', default=180, minimum=32, maximum=999)
        self.qwen_max_tokens_spin_box = FocusedScrollSettingsSpinBox(
            key='qwen_max_new_tokens', default=256, minimum=32, maximum=999)
        self.gpu_index_spin_box = FocusedScrollSettingsSpinBox(
            key='gpu_index', default=self.gpu_memory_info.max_device_index,
            minimum=0,
            maximum=max(0, self.gpu_memory_info.device_count - 1))

        gpu_note = QLabel(tr(format_gpu_memory_note(
            self.gpu_memory_info, self.safe_qwen_model_id)).format(
                vram=self.gpu_memory_info.max_vram_gb,
                model=self.safe_qwen_model_id.rsplit('/', 1)[-1]))
        gpu_note.setWordWrap(True)
        gpu_note.setStyleSheet('color: #7db9d8;')
        if self.installed_model_ids:
            local_model_names = ', '.join(
                model_id.rsplit('/', 1)[-1]
                for model_id in self.installed_model_ids)
            local_models_note = QLabel(tr(
                'Local models detected and mounted: {models}').format(
                    models=local_model_names))
            local_models_note.setStyleSheet('color: #62c995;')
        else:
            local_models_note = QLabel(tr(
                'No complete local models detected. Missing models download only when first used.'))
            local_models_note.setStyleSheet('color: #d9a441;')
        local_models_note.setWordWrap(True)

        model_form.addRow(tr('Model 1'), self.joycaption_check_box)
        model_form.addRow(local_models_note)
        model_form.addRow(tr('JoyCaption version'), self.joycaption_model_combo_box)
        model_form.addRow(tr('JoyCaption prompt'), self.joycaption_prompt_text_edit)
        model_form.addRow(tr('Model 2'), self.qwen_check_box)
        model_form.addRow(gpu_note)
        model_form.addRow(tr('Qwen3-VL size'), self.qwen_model_combo_box)
        model_form.addRow(tr('Qwen3-VL prompt'), self.qwen_prompt_text_edit)
        model_form.addRow(tr('Write mode'), self.caption_position_combo_box)
        model_form.addRow(tr('Compute device'), self.device_combo_box)
        model_form.addRow(self.load_in_4_bit_check_box)
        model_form.addRow(tr('JoyCaption max tokens'),
                          self.joy_max_tokens_spin_box)
        model_form.addRow(tr('Qwen3-VL max tokens'),
                          self.qwen_max_tokens_spin_box)
        model_form.addRow(tr('GPU index'), self.gpu_index_spin_box)
        model_form.addRow(self.dataset_review_check_box)
        model_form.addRow(self.advanced_subject_guidance_check_box)

        self.advanced_subject_guidance_check_box.toggled.connect(
            self.confirm_advanced_subject_guidance)

        note = QLabel(tr(
            'Dual-model workflow: both models are selected by default. Models load sequentially to protect VRAM; output order is JoyCaption tags first, then Qwen3-VL Chinese description. Downloads stay in the model folder selected on first launch.'))
        note.setWordWrap(True)
        note.setStyleSheet('color: #666;')

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.addLayout(model_form)
        layout.addWidget(note)
        layout.addStretch()

    @Slot(str)
    def enforce_safe_qwen_model(self, model_id: str):
        if qwen_model_fits(model_id, self.gpu_memory_info.max_vram_gb):
            return
        QMessageBox.warning(
            self, tr('GPU memory protection'),
            tr('The selected Qwen model exceeds the conservative limit for the detected {vram:.1f} GB GPU. The application will use {model} to reduce out-of-memory risk.').format(
                vram=self.gpu_memory_info.max_vram_gb,
                model=self.safe_qwen_model_id.rsplit('/', 1)[-1]))
        self.qwen_model_combo_box.blockSignals(True)
        self.qwen_model_combo_box.setCurrentText(self.safe_qwen_model_id)
        self.qwen_model_combo_box.blockSignals(False)
        self.settings.setValue('qwen_model_id', self.safe_qwen_model_id)

    @Slot(bool)
    def confirm_advanced_subject_guidance(self, enabled: bool):
        if not enabled:
            return
        reply = QMessageBox.warning(
            self, tr('Advanced guidance'),
            tr('This optional mode adds attribute review and confirmation steps. It can improve consistency, but makes the workflow more complex and may over-constrain mixed datasets.'),
            QMessageBox.StandardButton.Ok
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if reply == QMessageBox.StandardButton.Cancel:
            self.advanced_subject_guidance_check_box.setChecked(False)

    def _common_model_settings(self, model_id: str, prompt: str,
                               max_new_tokens: int) -> dict:
        return {
            'model_id': model_id,
            'prompt': prompt,
            'caption_start': '',
            'device': self.device_combo_box.currentText(),
            'gpu_index': self.gpu_index_spin_box.value(),
            'load_in_4_bit': self.load_in_4_bit_check_box.isChecked(),
            'remove_tag_separators': False,
            'bad_words': '',
            'forced_words': '',
            'generation_parameters': {
                'min_new_tokens': 1,
                'max_new_tokens': max_new_tokens,
                'num_beams': 1,
                'length_penalty': 1.0,
                'do_sample': False,
                'temperature': 1.0,
                'top_k': 50,
                'top_p': 1.0,
                'repetition_penalty': 1.05,
                'no_repeat_ngram_size': 3,
            },
        }

    def get_caption_settings(self) -> dict:
        models = []
        if self.joycaption_check_box.isChecked():
            models.append(self._common_model_settings(
                self.joycaption_model_combo_box.currentText(),
                self.joycaption_prompt_text_edit.toPlainText(),
                self.joy_max_tokens_spin_box.value()))
        if self.qwen_check_box.isChecked():
            models.append(self._common_model_settings(
                self.qwen_model_combo_box.currentText(),
                self.qwen_prompt_text_edit.toPlainText(),
                self.qwen_max_tokens_spin_box.value()))
        return {
            'models': models,
            'caption_position': self.caption_position_combo_box.currentText(),
            'enable_dataset_review': self.dataset_review_check_box.isChecked(),
            'enable_advanced_subject_guidance': (
                self.advanced_subject_guidance_check_box.isChecked()),
        }


@Slot()
def restore_stdout_and_stderr():
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__


class AutoCaptioner(QDockWidget):
    caption_generated = Signal(QModelIndex, str, list)
    annotation_type_confirmed = Signal(str)

    def __init__(self, image_list_model: ImageListModel,
                 image_list: ImageList):
        super().__init__()
        self.image_list_model = image_list_model
        self.image_list = image_list
        self.settings = get_settings()
        self.is_captioning = False
        self.captioning_thread = None
        self.processor = None
        self.model = None
        self.model_id: str | None = None
        self.model_device_type: str | None = None
        self.is_model_loaded_in_4_bit = None
        self.replace_last_console_text_edit_block = False
        self.annotation_context_provider = None
        self.pending_captioning = None

        self.setObjectName('auto_captioner')
        self.setWindowTitle(tr('Auto-Captioner'))
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea
                             | Qt.DockWidgetArea.RightDockWidgetArea)

        container = QWidget()
        container.setObjectName('captionPanel')
        layout = QVBoxLayout(container)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)

        hero = QFrame()
        hero.setObjectName('captionHero')
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(20, 18, 20, 20)
        signature = QLabel()
        signature.setAlignment(Qt.AlignmentFlag.AlignCenter)
        signature.setPixmap(QPixmap(get_resource_path(
            Path('images/p-signature.svg'))).scaled(
                112, 112, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        hero_title = QLabel(tr('Dual visual semantic annotation'))
        hero_title.setObjectName('captionHeroTitle')
        hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_subtitle = QLabel('JoyCaption  ×  Qwen3-VL')
        hero_subtitle.setObjectName('captionHeroSubtitle')
        hero_subtitle.setFont(QFont('Times New Roman', 12))
        hero_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.start_cancel_button = TallPushButton(
            tr('Generate TAGS + Chinese description'))
        self.start_cancel_button.setObjectName('captionStartButton')
        self.start_cancel_button.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/ai-tag.svg')))))
        self.start_cancel_button.setMinimumHeight(62)
        hero_layout.addWidget(signature)
        hero_layout.addWidget(hero_title)
        hero_layout.addWidget(hero_subtitle)
        hero_layout.addSpacing(8)
        hero_layout.addWidget(self.start_cancel_button)
        layout.addWidget(hero, stretch=3)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFormat(tr(
            '{value} / {maximum} tasks ({percent}%)').format(
                value='%v', maximum='%m', percent='%p'))
        self.progress_bar.hide()
        self.console_text_edit = QPlainTextEdit()
        set_text_edit_height(self.console_text_edit, 5)
        self.console_text_edit.setReadOnly(True)
        self.console_text_edit.hide()

        layout.addWidget(self.progress_bar)
        layout.addWidget(self.console_text_edit)

        self.clear_model_button = QPushButton(tr('Clear loaded models'))
        self.clear_model_button.setObjectName('clearModelButton')
        self.clear_model_button.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/refresh.svg')))))
        layout.addWidget(self.clear_model_button)

        self.settings_toggle = QToolButton()
        self.settings_toggle.setObjectName('settingsToggle')
        self.settings_toggle.setIcon(QIcon(str(get_resource_path(
            Path('images/icons/settings.svg')))))
        self.settings_toggle.setText(tr('Caption settings') + '  ▸')
        self.settings_toggle.setCheckable(True)
        self.settings_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(self.settings_toggle)

        self.caption_settings_form = CaptionSettingsForm()
        self.caption_settings_form.setObjectName('captionSettings')
        self.caption_settings_form.hide()
        layout.addWidget(self.caption_settings_form)

        layout.addStretch(2)
        credits = QFrame()
        credits.setObjectName('creditsPanel')
        credits.setMinimumHeight(88)
        credits.setMaximumHeight(112)
        credits_layout = QHBoxLayout(credits)
        credits_layout.setContentsMargins(8, 6, 8, 6)
        seal = QLabel()
        seal.setPixmap(QPixmap(get_resource_path(
            Path('images/guoke-seal.png'))).scaled(
                78, 78, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        credit_text = QLabel(
            '<span style="font-family: Times New Roman; font-size: 15px; '
            'font-weight: 600;">LoRA Dataset Captioner</span><br>'
            '<span style="color:#8ca2b5; font-size: 11px;">'
            'PAseer Version · Beta 0.2<br>Creator · 过客 · GPL-3.0<br>'
            'Based on TagGUI 1.34.0</span>')
        credit_text.setTextFormat(Qt.TextFormat.RichText)
        credits_layout.addWidget(credit_text, stretch=1)
        credits_layout.addWidget(seal, alignment=Qt.AlignmentFlag.AlignRight
                                 | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(credits)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(container)
        self.setWidget(scroll_area)

        self.start_cancel_button.clicked.connect(
            self.start_or_cancel_captioning)
        self.settings_toggle.toggled.connect(self.toggle_settings)
        self.clear_model_button.clicked.connect(self.clear_loaded_models)

    def set_annotation_context_provider(self, provider):
        self.annotation_context_provider = provider

    @Slot(bool)
    def toggle_settings(self, expanded: bool):
        self.caption_settings_form.setVisible(expanded)
        self.settings_toggle.setText(
            tr('Caption settings') + ('  ▾' if expanded else '  ▸'))

    @Slot()
    def start_or_cancel_captioning(self):
        if self.is_captioning:
            self.captioning_thread.is_canceled = True
            self.start_cancel_button.setEnabled(False)
            self.start_cancel_button.setText(tr('Cancelling...'))
        else:
            self.generate_captions()

    def set_is_captioning(self, is_captioning: bool):
        self.is_captioning = is_captioning
        self.clear_model_button.setDisabled(is_captioning)
        text = (tr('Cancel captioning') if is_captioning
                else tr('Generate TAGS + Chinese description'))
        self.start_cancel_button.setText(text)

    @Slot(str)
    def update_console_text_edit(self, text: str):
        text, replace_previous_line = sanitize_console_output(text)
        if replace_previous_line:
            self.replace_last_console_text_edit_block = True
        if not text:
            return
        if self.console_text_edit.isHidden():
            self.console_text_edit.show()
        if self.replace_last_console_text_edit_block:
            self.replace_last_console_text_edit_block = False
            self.console_text_edit.moveCursor(QTextCursor.MoveOperation.End)
            self.console_text_edit.moveCursor(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor)
            self.console_text_edit.textCursor().removeSelectedText()
            self.console_text_edit.textCursor().deletePreviousChar()
        self.console_text_edit.appendPlainText(text)

    @Slot()
    def show_alert(self):
        if self.captioning_thread.is_canceled:
            return
        alert = QMessageBox()
        if self.captioning_thread.is_error:
            alert.setIcon(QMessageBox.Icon.Critical)
            alert.setText(tr('Captioning failed. See the captioning console.'))
        else:
            alert.setIcon(QMessageBox.Icon.Information)
            alert.setText(tr('Captioning complete.'))
        alert.exec()

    @Slot()
    def generate_captions(self):
        caption_settings = self.caption_settings_form.get_caption_settings()
        if not caption_settings['models']:
            QMessageBox.warning(self, tr('No model selected'),
                                tr('Select at least JoyCaption or Qwen3-VL.'))
            return
        selected_image_indices = self.image_list.get_selected_image_indices()
        selected_image_count = len(selected_image_indices)
        if selected_image_count == 0:
            return
        show_alert_when_finished = False
        if selected_image_count > 1:
            dialog = CaptionMultipleImagesDialog(selected_image_count)
            if dialog.exec() != QMessageBox.StandardButton.Yes:
                return
            show_alert_when_finished = dialog.show_alert_check_box.isChecked()

        annotation_context = ({'trigger_word': '', 'annotation_type': 'auto'}
                              if self.annotation_context_provider is None
                              else self.annotation_context_provider())
        annotation_context['trigger_word'] = str(
            annotation_context.get('trigger_word', '')).strip()
        annotation_type = annotation_context.get('annotation_type', 'auto')
        should_review = (
            bool(annotation_context['trigger_word'])
            and annotation_type == 'auto'
            and caption_settings['enable_dataset_review'])
        if should_review:
            qwen_settings = next(
                (model_settings for model_settings in caption_settings['models']
                 if model_settings['model_id'] in QWEN_MODELS), None)
            if qwen_settings is None:
                QMessageBox.warning(
                    self, tr('Qwen required'),
                    tr('Automatic 5-image review requires Qwen3-VL. Enable Qwen or choose the trigger type manually.'))
                return
            self.start_dataset_review(
                caption_settings, selected_image_indices,
                show_alert_when_finished, annotation_context, qwen_settings)
            return

        if (annotation_context['trigger_word']
                and caption_settings['enable_advanced_subject_guidance']):
            suggested_type = (annotation_type if annotation_type != 'auto'
                              else 'style')
            manual_result = DatasetReviewResult(
                annotation_type=suggested_type, confidence=1.0,
                reason=tr('The type was selected manually. Confirm any optional subject traits before captioning.'),
                common_traits='')
            review_dialog = DatasetReviewDialog(
                manual_result, annotation_context['trigger_word'], 0, True,
                parent=self)
            if review_dialog.exec() != DatasetReviewDialog.DialogCode.Accepted:
                return
            annotation_context.update(review_dialog.annotation_context())
            self.annotation_type_confirmed.emit(
                annotation_context['annotation_type'])

        self.prepare_annotation_context(caption_settings, annotation_context)
        self.start_captioning(caption_settings, selected_image_indices,
                              show_alert_when_finished)

    def prepare_annotation_context(self, caption_settings: dict,
                                   annotation_context: dict):
        if not annotation_context.get('trigger_word'):
            caption_settings['annotation_context'] = None
            return
        caption_settings['annotation_context'] = annotation_context
        for model_settings in caption_settings['models']:
            model_settings['prompt'] = add_annotation_guidance(
                model_settings['prompt'], model_settings['model_id'],
                annotation_context)

    def start_dataset_review(self, caption_settings: dict,
                             selected_image_indices: list[QModelIndex],
                             show_alert_when_finished: bool,
                             annotation_context: dict,
                             qwen_settings: dict):
        dataset_directory = self.image_list_model.directory_path
        if dataset_directory is None or self.image_list_model.rowCount() == 0:
            return
        cleanup_review_cache(dataset_directory)
        review_settings = qwen_settings.copy()
        review_settings['generation_parameters'] = (
            qwen_settings['generation_parameters'].copy())
        review_settings['generation_parameters']['max_new_tokens'] = 160
        review_settings['preserve_raw_output'] = True
        self.pending_captioning = (
            caption_settings, selected_image_indices,
            show_alert_when_finished, annotation_context)

        models_directory = Path(self.settings.value(
            'models_directory_path',
            defaultValue=DEFAULT_SETTINGS['models_directory_path'], type=str))
        self.captioning_thread = DatasetReviewThread(
            self, self.image_list_model, review_settings, models_directory,
            dataset_directory)
        self.captioning_thread.text_outputted.connect(
            self.update_console_text_edit)
        self.captioning_thread.clear_console_text_edit_requested.connect(
            self.console_text_edit.clear)
        self.captioning_thread.finished.connect(
            self.finish_dataset_review)
        self.set_is_captioning(True)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        sys.stdout = self.captioning_thread
        sys.stderr = self.captioning_thread
        self.captioning_thread.start()

    @Slot()
    def finish_dataset_review(self):
        restore_stdout_and_stderr()
        review_thread: DatasetReviewThread = self.captioning_thread
        pending_captioning = self.pending_captioning
        self.pending_captioning = None
        dataset_directory = review_thread.dataset_directory
        self.progress_bar.hide()

        if review_thread.is_canceled:
            cleanup_review_cache(dataset_directory)
            self.release_loaded_model()
            self.set_is_captioning(False)
            self.start_cancel_button.setEnabled(True)
            return
        if review_thread.error_message or review_thread.result is None:
            cleanup_review_cache(dataset_directory)
            self.release_loaded_model()
            self.set_is_captioning(False)
            self.start_cancel_button.setEnabled(True)
            QMessageBox.critical(
                self, tr('Dataset review failed'),
                tr('The 5-image commonality review failed: {error}').format(
                    error=review_thread.error_message or tr('Unknown error')))
            return

        caption_settings, selected_image_indices, show_alert, context = (
            pending_captioning)
        review_dialog = DatasetReviewDialog(
            review_thread.result, context['trigger_word'],
            len(review_thread.sample_indices),
            caption_settings['enable_advanced_subject_guidance'], parent=self)
        accepted = (review_dialog.exec()
                    == DatasetReviewDialog.DialogCode.Accepted)
        cleanup_review_cache(dataset_directory)
        if not accepted:
            self.release_loaded_model()
            self.set_is_captioning(False)
            self.start_cancel_button.setEnabled(True)
            return

        context.update(review_dialog.annotation_context())
        self.annotation_type_confirmed.emit(context['annotation_type'])
        self.prepare_annotation_context(caption_settings, context)
        # Qwen is already resident after the review. Run it first and reuse
        # that exact model instance, then release it once before JoyCaption.
        # Keep the file output order independent from execution order.
        caption_settings['output_model_order'] = [
            model_settings['model_id']
            for model_settings in caption_settings['models']
        ]
        caption_settings['models'].sort(
            key=lambda model_settings:
            0 if model_settings['model_id'] in QWEN_MODELS else 1)
        caption_settings['defer_caption_emission'] = True
        self.start_captioning(caption_settings, selected_image_indices,
                              show_alert)

    def release_loaded_model(self):
        self.processor = None
        self.model = None
        self.model_id = None
        self.model_device_type = None
        self.is_model_loaded_in_4_bit = None
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
        except (ImportError, RuntimeError):
            pass

    @Slot()
    def clear_loaded_models(self):
        if self.is_captioning:
            return
        self.release_loaded_model()
        self.update_console_text_edit(tr(
            'Loaded models and CUDA cache were cleared.'))

    def start_captioning(self, caption_settings: dict,
                         selected_image_indices: list[QModelIndex],
                         show_alert_when_finished: bool):
        selected_image_count = len(selected_image_indices)

        self.set_is_captioning(True)
        if caption_settings['caption_position'] != CaptionPosition.DO_NOT_ADD:
            self.image_list_model.add_to_undo_stack(
                action_name=f'Generate {pluralize("Caption", selected_image_count)}',
                should_ask_for_confirmation=selected_image_count > 1)

        total_work = selected_image_count * len(caption_settings['models'])
        self.progress_bar.setRange(0, total_work)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        models_directory = Path(self.settings.value(
            'models_directory_path',
            defaultValue=DEFAULT_SETTINGS['models_directory_path'], type=str))

        self.captioning_thread = CaptioningThread(
            self, self.image_list_model, selected_image_indices,
            caption_settings, get_tag_separator(), models_directory)
        self.captioning_thread.text_outputted.connect(
            self.update_console_text_edit)
        self.captioning_thread.clear_console_text_edit_requested.connect(
            self.console_text_edit.clear)
        self.captioning_thread.caption_generated.connect(
            self.caption_generated)
        self.captioning_thread.progress_bar_update_requested.connect(
            self.progress_bar.setValue)
        self.captioning_thread.finished.connect(
            lambda: self.set_is_captioning(False))
        self.captioning_thread.finished.connect(restore_stdout_and_stderr)
        self.captioning_thread.finished.connect(self.progress_bar.hide)
        self.captioning_thread.finished.connect(
            lambda: self.start_cancel_button.setEnabled(True))
        if show_alert_when_finished:
            self.captioning_thread.finished.connect(self.show_alert)
        sys.stdout = self.captioning_thread
        sys.stderr = self.captioning_thread
        self.captioning_thread.start()
