import random
import traceback
import gc
from pathlib import Path

from PySide6.QtCore import QModelIndex, QThread, Qt, Signal

from auto_captioning.annotation_context import (
    DatasetReviewResult, build_dataset_review_prompt,
    build_single_sample_review_prompt, combine_dataset_review_results,
    parse_dataset_review_response, write_review_cache)
from auto_captioning.models.qwen3_vl import Qwen3VL
from models.image_list_model import ImageListModel
from utils.image import Image


class DatasetReviewThread(QThread):
    text_outputted = Signal(str)
    clear_console_text_edit_requested = Signal()

    def __init__(self, parent, image_list_model: ImageListModel,
                 qwen_settings: dict, models_directory_path: Path,
                 dataset_directory: Path):
        super().__init__(parent)
        self.image_list_model = image_list_model
        self.qwen_settings = qwen_settings
        self.models_directory_path = models_directory_path
        self.dataset_directory = dataset_directory
        self.tag_separator = ', '
        self.is_canceled = False
        self.result: DatasetReviewResult | None = None
        self.error_message = ''
        self.sample_indices: list[QModelIndex] = []

    def run(self):
        try:
            image_count = self.image_list_model.rowCount()
            sample_rows = random.SystemRandom().sample(
                range(image_count), k=min(5, image_count))
            self.sample_indices = [self.image_list_model.index(row)
                                   for row in sample_rows]
            images: list[Image] = [self.image_list_model.data(
                index, Qt.ItemDataRole.UserRole)
                                   for index in self.sample_indices]
            cache_prompt = build_dataset_review_prompt(len(images))
            prompt = build_single_sample_review_prompt()
            sample_paths = [image.path for image in images]
            try:
                write_review_cache(self.dataset_directory, sample_paths,
                                   cache_prompt)
            except OSError as exception:
                print(f'Could not create .tagcache/review.json: {exception}')
            print(f'Reviewing {len(images)} random dataset samples with Qwen...')

            review_settings = self.qwen_settings.copy()
            review_settings['prompt'] = prompt
            model = Qwen3VL(captioning_thread_=self,
                            caption_settings=review_settings)
            error_message = model.get_error_message()
            if error_message:
                raise RuntimeError(error_message)
            model.load_processor_and_model()
            model.monkey_patch_after_loading()
            if self.is_canceled:
                return
            per_image_results = []
            for image_index, image in enumerate(images, start=1):
                if self.is_canceled:
                    return
                print(f'Review sample {image_index}/{len(images)}: '
                      f'{image.path.name}')
                image_prompt = model.get_image_prompt(image)
                model_inputs = model.get_model_inputs(image_prompt, image)
                response, _ = model.generate_caption(model_inputs, image_prompt)
                per_image_results.append(parse_dataset_review_response(response))
                self.clear_cuda_memory()
            self.result = combine_dataset_review_results(per_image_results)
            try:
                write_review_cache(self.dataset_directory, sample_paths,
                                   cache_prompt, self.result)
            except OSError as exception:
                print(f'Could not update .tagcache/review.json: {exception}')
        except Exception as exception:
            self.error_message = str(exception) or exception.__class__.__name__
            traceback.print_exc()

    @staticmethod
    def clear_cuda_memory():
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
        except (ImportError, RuntimeError):
            pass

    def write(self, text: str):
        self.text_outputted.emit(text)

    def flush(self):
        return
