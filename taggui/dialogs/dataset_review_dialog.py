from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QPlainTextEdit,
                               QVBoxLayout)

from auto_captioning.annotation_context import DatasetReviewResult
from utils.i18n import tr


class DatasetReviewDialog(QDialog):
    def __init__(self, result: DatasetReviewResult, trigger_word: str,
                 sample_count: int, advanced_guidance_enabled: bool,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Dataset commonality review'))
        self.setMinimumWidth(560)

        intro = QLabel(tr(
            'Qwen reviewed {count} random samples. Confirm or change the shared concept before captioning.').format(
                count=sample_count))
        intro.setWordWrap(True)

        self.annotation_type_combo_box = QComboBox()
        type_options = (
            ('character', tr('Character')),
            ('style', tr('Art style')),
            ('object', tr('Object')),
            ('background', tr('Background')),
        )
        for value, label in type_options:
            self.annotation_type_combo_box.addItem(label, value)
        recommended_index = self.annotation_type_combo_box.findData(
            result.annotation_type)
        if recommended_index >= 0:
            self.annotation_type_combo_box.setCurrentIndex(recommended_index)

        reason = QLabel(result.reason)
        reason.setWordWrap(True)
        vote_count = result.vote_count or round(
            result.confidence * (result.sample_count or sample_count))
        vote_total = result.sample_count or sample_count
        consistency_text = f'{result.confidence:.0%}'
        if vote_total:
            consistency_text += tr(' ({votes}/{total} samples agree)').format(
                votes=vote_count, total=vote_total)
        consistency = QLabel(consistency_text)
        consistency.setToolTip(tr(
            'Sample consistency shows how many reviewed images reached the same type decision. It is not an absolute accuracy score.'))
        trigger = QLabel(trigger_word)
        trigger.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        trigger.setToolTip(tr(
            'The trigger word is entirely user-defined. It may be a name, original token, or any other text.'))

        form = QFormLayout()
        form.addRow(tr('Trigger word'), trigger)
        form.addRow(tr('Recommended type'), self.annotation_type_combo_box)
        form.addRow(tr('Sample consistency'), consistency)
        form.addRow(tr('Review reason'), reason)

        self.attributes_text_edit = QPlainTextEdit()
        self.attributes_text_edit.setPlaceholderText(tr(
            'Optional confirmed traits, for example: colors, clothing, material, hairstyle'))
        self.attributes_text_edit.setPlainText(result.common_traits)
        self.attributes_text_edit.setMaximumHeight(100)
        if advanced_guidance_enabled:
            warning = QLabel(tr(
                'Advanced subject guidance is enabled. Confirming attributes can improve consistency, but adds manual decisions and may over-constrain mixed images.'))
            warning.setWordWrap(True)
            warning.setStyleSheet('color: #d9a441;')
            form.addRow(warning)
            form.addRow(tr('Confirmed subject traits'),
                        self.attributes_text_edit)
        else:
            self.attributes_text_edit.hide()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def annotation_context(self) -> dict:
        return {
            'annotation_type': self.annotation_type_combo_box.currentData(),
            'attributes': (self.attributes_text_edit.toPlainText().strip()
                           if self.attributes_text_edit.isVisible() else ''),
        }
