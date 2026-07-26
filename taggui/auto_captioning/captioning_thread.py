from datetime import datetime
from pathlib import Path
from time import perf_counter

from PIL import UnidentifiedImageError
from PySide6.QtCore import QModelIndex, QThread, Qt, Signal

from auto_captioning.auto_captioning_model import AutoCaptioningModel
from auto_captioning.annotation_context import apply_annotation_context
from auto_captioning.models_list import get_model_class
from models.image_list_model import ImageListModel
from utils.enums import CaptionPosition
from utils.gpu import clear_cuda_memory
from utils.image import Image
from utils.settings import get_tag_separator


def add_caption_to_tags(tags: list[str], caption: str,
                        caption_position: CaptionPosition) -> list[str]:
    if caption_position == CaptionPosition.DO_NOT_ADD or not caption:
        return tags
    tag_separator = get_tag_separator()
    new_tags = caption.split(tag_separator)
    # Make a copy of the tags so that the tags in the image list model are not
    # modified.
    tags = tags.copy()
    if caption_position == CaptionPosition.BEFORE_FIRST_TAG:
        tags[:0] = new_tags
    elif caption_position == CaptionPosition.AFTER_LAST_TAG:
        tags.extend(new_tags)
    elif caption_position == CaptionPosition.OVERWRITE_FIRST_TAG:
        if tags:
            tags[:1] = new_tags
        else:
            tags = new_tags
    elif caption_position == CaptionPosition.OVERWRITE_ALL_TAGS:
        tags = new_tags
    return tags


def format_duration(seconds: float) -> str:
    seconds_per_minute = 60
    seconds_per_hour = 60 * seconds_per_minute
    seconds_per_day = 24 * seconds_per_hour
    if seconds < seconds_per_minute:
        return f'{seconds:.1f} seconds'
    if seconds < seconds_per_hour:
        minutes = seconds / seconds_per_minute
        return f'{minutes:.1f} minutes'
    if seconds < seconds_per_day:
        hours = seconds / seconds_per_hour
        return f'{hours:.1f} hours'
    days = seconds / seconds_per_day
    return f'{days:.1f} days'


class CaptioningThread(QThread):
    text_outputted = Signal(str)
    clear_console_text_edit_requested = Signal()
    # The image index, the caption, and the tags with the caption added. The
    # third parameter must be declared as `list` instead of `list[str]` for it
    # to work.
    caption_generated = Signal(QModelIndex, str, list)
    progress_bar_update_requested = Signal(int)

    def __init__(self, parent, image_list_model: ImageListModel,
                 selected_image_indices: list[QModelIndex],
                 caption_settings: dict, tag_separator: str,
                 models_directory_path: Path | None):
        super().__init__(parent)
        self.image_list_model = image_list_model
        self.selected_image_indices = selected_image_indices
        self.caption_settings = caption_settings
        self.tag_separator = tag_separator
        self.models_directory_path = models_directory_path
        self.annotation_context = caption_settings.get('annotation_context')
        self.is_error = False
        self.is_canceled = False

    def get_combined_caption(self, image_row: int,
                             generated_captions: dict) -> str:
        captions = generated_captions.get(image_row, {})
        output_order = self.caption_settings.get('output_model_order')
        if not output_order:
            output_order = [model['model_id']
                            for model in self.caption_settings['models']]
        return self.tag_separator.join(
            caption for model_id in output_order
            for caption in [captions.get(model_id, '')]
            if caption)

    def run_model(self, model_settings: dict, generated_captions: dict,
                  work_offset: int, emit_intermediate_results: bool):
        model_id = model_settings['model_id']
        model_class = get_model_class(model_id)
        model: AutoCaptioningModel = model_class(
            captioning_thread_=self, caption_settings=model_settings)
        error_message = model.get_error_message()
        if error_message:
            self.is_error = True
            self.clear_console_text_edit_requested.emit()
            print(error_message)
            return
        model.load_processor_and_model()
        model.monkey_patch_after_loading()
        if self.is_canceled:
            print('Canceled captioning.')
            return
        selected_image_count = len(self.selected_image_indices)
        are_multiple_images_selected = selected_image_count > 1
        captioning_start_datetime = datetime.now()
        captioning_message = model.get_captioning_message(
            are_multiple_images_selected, captioning_start_datetime)
        print(captioning_message)
        for i, image_index in enumerate(self.selected_image_indices):
            start_time = perf_counter()
            if self.is_canceled:
                print('Canceled captioning.')
                return
            image: Image = self.image_list_model.data(image_index,
                                                      Qt.ItemDataRole.UserRole)
            image_prompt = model.get_image_prompt(image)
            try:
                model_inputs = model.get_model_inputs(image_prompt, image)
            except UnidentifiedImageError:
                print(f'Skipping {image.path.name} because its file format is '
                      'not supported or it is a corrupted image.')
                continue
            caption, console_output_caption = model.generate_caption(
                model_inputs, image_prompt)
            generated_captions.setdefault(image_index.row(), {})[model_id] = (
                caption)
            if emit_intermediate_results:
                combined = self.get_combined_caption(image_index.row(),
                                                     generated_captions)
                tags = add_caption_to_tags(image.tags, combined,
                                           self.caption_settings[
                                               'caption_position'])
                if self.caption_settings['caption_position'] != (
                        CaptionPosition.DO_NOT_ADD):
                    tags = apply_annotation_context(tags,
                                                    self.annotation_context)
                self.caption_generated.emit(image_index, combined, tags)
            self.progress_bar_update_requested.emit(work_offset + i + 1)
            if i == 0 and not are_multiple_images_selected:
                self.clear_console_text_edit_requested.emit()
            if console_output_caption is None:
                console_output_caption = caption
            print(f'{image.path.name} ({perf_counter() - start_time:.1f} s):\n'
                  f'{console_output_caption}')
        if are_multiple_images_selected:
            captioning_end_datetime = datetime.now()
            total_captioning_duration = ((captioning_end_datetime
                                          - captioning_start_datetime)
                                         .total_seconds())
            average_captioning_duration = (total_captioning_duration /
                                           selected_image_count)
            print(f'Finished captioning {selected_image_count} images in '
                  f'{format_duration(total_captioning_duration)} '
                  f'({average_captioning_duration:.1f} s/image) at '
                  f'{captioning_end_datetime.strftime("%Y-%m-%d %H:%M:%S")}.')

    def release_model(self):
        parent = self.parent()
        if hasattr(parent, 'release_loaded_model'):
            parent.release_loaded_model()
        else:
            parent.processor = None
            parent.model = None
            parent.model_id = None
            clear_cuda_memory()

    def run_captioning(self):
        models = self.caption_settings['models']
        caption_position = self.caption_settings['caption_position']
        emit_intermediate_results = caption_position in (
            CaptionPosition.AFTER_LAST_TAG,
            CaptionPosition.OVERWRITE_ALL_TAGS,
        ) and not self.caption_settings.get('defer_caption_emission', False)
        generated_captions = {index.row(): {}
                              for index in self.selected_image_indices}

        self.clear_console_text_edit_requested.emit()
        for model_index, model_settings in enumerate(models):
            if self.is_canceled:
                print('Canceled captioning.')
                return
            print(f'\n=== Model {model_index + 1}/{len(models)}: '
                  f'{model_settings["model_id"]} ===')
            self.run_model(model_settings, generated_captions,
                           model_index * len(self.selected_image_indices),
                           emit_intermediate_results)
            self.release_model()

        if not emit_intermediate_results:
            # Reapply the combined result once for the less common positions.
            for image_index in self.selected_image_indices:
                image: Image = self.image_list_model.data(
                    image_index, Qt.ItemDataRole.UserRole)
                combined = self.get_combined_caption(image_index.row(),
                                                     generated_captions)
                tags = add_caption_to_tags(image.tags, combined,
                                           caption_position)
                if caption_position != CaptionPosition.DO_NOT_ADD:
                    tags = apply_annotation_context(
                        tags, self.annotation_context)
                self.caption_generated.emit(image_index, combined, tags)

    def run(self):
        try:
            self.run_captioning()
        except Exception as exception:
            self.is_error = True
            # Show the error message in the console text edit.
            raise exception

    def write(self, text: str):
        self.text_outputted.emit(text)
