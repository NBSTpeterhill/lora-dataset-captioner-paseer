from pathlib import Path

from auto_captioning.auto_captioning_model import (AutoCaptioningModel,
                                                   is_model_directory_complete)
from auto_captioning.models.joycaption import Joycaption
from auto_captioning.models.qwen3_vl import Qwen3VL


JOYCAPTION_MODELS = [
    'fancyfeast/llama-joycaption-beta-one-hf-llava',
    'fancyfeast/llama-joycaption-alpha-two-hf-llava',
]
JOYCAPTION_MODEL = JOYCAPTION_MODELS[0]
QWEN_MODELS = [
    'Qwen/Qwen3-VL-2B-Instruct',
    'Qwen/Qwen3-VL-4B-Instruct',
    'Qwen/Qwen3-VL-8B-Instruct',
]
MODELS = [*JOYCAPTION_MODELS, *QWEN_MODELS]

MODEL_DIRECTORY_NAMES = {
    JOYCAPTION_MODELS[0]: 'JoyCaption-Beta-One',
    JOYCAPTION_MODELS[1]: 'JoyCaption-Alpha-Two',
    QWEN_MODELS[0]: 'Qwen3-VL-2B-Instruct',
    QWEN_MODELS[1]: 'Qwen3-VL-4B-Instruct',
    QWEN_MODELS[2]: 'Qwen3-VL-8B-Instruct',
}


def get_model_class(model_id: str) -> type[AutoCaptioningModel]:
    if 'qwen3-vl' in model_id.lower():
        return Qwen3VL
    return Joycaption


def get_model_directory_name(model_id: str) -> str:
    return MODEL_DIRECTORY_NAMES.get(model_id, model_id.rsplit('/', 1)[-1])


def get_installed_model_ids(models_directory: Path) -> list[str]:
    installed_model_ids = []
    for model_id in MODELS:
        model_directory = models_directory / get_model_directory_name(model_id)
        if is_model_directory_complete(model_directory):
            installed_model_ids.append(model_id)
    return installed_model_ids
