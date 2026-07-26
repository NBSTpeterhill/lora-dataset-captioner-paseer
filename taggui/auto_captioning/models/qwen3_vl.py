import re

import torch
from transformers import Qwen3VLForConditionalGeneration

from auto_captioning.auto_captioning_model import AutoCaptioningModel
from utils.image import Image


class Qwen3VL(AutoCaptioningModel):
    dtype = torch.bfloat16
    transformers_model_class = Qwen3VLForConditionalGeneration

    @staticmethod
    def get_default_prompt() -> str:
        return (
            '用一段简洁、准确、客观的中文自然语言描述这张图片。'
            '说明主体、外观、动作、环境、构图和视觉风格；'
            '不要使用标签列表，不要猜测图中无法确认的信息。'
        )

    def get_model_inputs(self, image_prompt: str, image: Image):
        pil_image = self.load_image(image)
        messages = [{
            'role': 'user',
            'content': [
                {'type': 'image', 'image': pil_image},
                {'type': 'text', 'text': image_prompt},
            ],
        }]
        model_inputs = self.processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True,
            return_dict=True, return_tensors='pt')
        return model_inputs.to(self.device)

    def get_multi_image_inputs(self, image_prompt: str,
                               images: list[Image]):
        content = [
            {'type': 'image', 'image': self.load_image(image)}
            for image in images
        ]
        content.append({'type': 'text', 'text': image_prompt})
        messages = [{'role': 'user', 'content': content}]
        model_inputs = self.processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True,
            return_dict=True, return_tensors='pt')
        return model_inputs.to(self.device)

    def get_caption_from_generated_tokens(
            self, generated_token_ids: torch.Tensor, image_prompt: str) -> str:
        input_length = self._last_input_length
        output_ids = generated_token_ids[:, input_length:]
        caption = self.processor.batch_decode(
            output_ids, skip_special_tokens=True,
            clean_up_tokenization_spaces=False)[0].strip()
        if self.caption_settings.get('preserve_raw_output', False):
            return caption
        # Keep the natural-language description as one TagGUI field.
        caption = re.sub(r'\s+', ' ', caption).replace(',', '，')
        return caption

    def generate_caption(self, model_inputs, image_prompt: str):
        self._last_input_length = model_inputs.input_ids.shape[1]
        return super().generate_caption(model_inputs, image_prompt)
