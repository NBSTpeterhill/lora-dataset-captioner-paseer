# LoRA Dataset Captioner - PAseer User Guide / 使用帮助

LoRA Dataset Captioner - PAseer Beta 0.2 is a local image-annotation workstation based on TagGUI 1.34.0. It combines JoyCaption's English anime/booru tags with Qwen3-VL's Chinese natural-language descriptions. Models and image data stay on your computer.

LoRA Dataset Captioner - PAseer Beta 0.2 是基于 TagGUI 1.34.0 改造的本地图像打标工作台。它将 JoyCaption 的英文动漫/booru tags 与 Qwen3-VL 的中文自然语言描述组合起来；模型和图像数据均保留在本机。

## Quick Start / 快速开始

1. Click **Load folder** to open a dataset folder, or use **File > Load Directory**.
2. Select one or more images in the lower-left image list.
3. Expand **Caption settings** if needed. Enable JoyCaption, Qwen3-VL, or both.
4. Click **Generate TAGS + Chinese description**. The progress bar counts every image/model task.
5. Review and edit the combined text in the middle panel. Captions are saved as UTF-8 `.txt` files beside each image.

1. 点击 **加载文件夹** 打开数据集目录，或使用 **文件 > 加载目录**。
2. 在左下图像列表中选择一张或多张图片。
3. 如需调整，展开 **参数设置**；可启用 JoyCaption、Qwen3-VL，或同时启用两者。
4. 点击 **一键生成 TAGS + 中文描述**。进度条按每张图片、每个模型分别计数。
5. 在中间区域检查并手动修改合并文本。结果以 UTF-8 编码的同名 `.txt` 文件保存在图片旁边。

## Trigger Words and Dataset Review / 触发词与数据集审查

Enter any user-defined trigger word above the image preview—such as a character name, an original token, or any custom text—then choose its type: Auto infer, Character, Art style, Object, or Background. The trigger word is always written before the generated JoyCaption tags and Qwen description.

When **Auto infer** and **5-image dataset commonality review** are enabled, Qwen randomly samples up to five images from the loaded dataset. It recommends Character, Art style, Object, or Background and asks you to confirm the result. Mixed or inconsistent subjects favor Art style. Review prompts and results temporarily use `.tagcache/review.json` inside the dataset; the application removes this file after confirmation or cancellation.

The review dialog's **Sample consistency** is the fraction of sampled images that voted for the same type (for example, 5/5 = 100%). It is not an absolute accuracy guarantee.

The optional **Advanced subject attribute guidance** setting adds an editable attribute-confirmation step. It may help with a consistent character—for example, preventing a long-haired male character from being mislabeled as female—but it also makes the workflow more complex and may over-constrain mixed datasets.

在图片预览上方填写任意自定义触发词即可，例如角色名字、原创字符或其他文本，再选择“自动判断、角色、画风、物品、背景”之一。触发词会始终写在 JoyCaption tags 与 Qwen 中文描述之前，不会被程序限制格式或自动改写。

启用 **自动判断** 和 **随机 5 图数据集共性审查** 后，Qwen 会从当前加载的数据集中随机抽取最多五张图片，判断共同概念更接近角色、画风、物品还是背景，并要求用户确认。主体杂乱或不一致时优先建议画风。审查提示与结果会临时写入数据集内的 `.tagcache/review.json`，确认或取消后自动清理。

审查窗口中的 **样本一致性** 表示投票支持同一类型的样本比例，例如 5/5 即 100%；它不是绝对正确率保证。

可选的 **高级主体属性指导** 会增加一个可编辑的属性确认步骤。例如，它可用于减少误判的情况，但也会让流程更复杂，并可能对混合数据集造成过度约束。

## Models / 模型

- **JoyCaption Beta One (default / 默认)**: the newest official JoyCaption version supported by this build; recommended for anime understanding and comma-separated English booru tags.
- **JoyCaption Alpha Two**: the earlier official version, retained for output comparison and compatibility.
- **Qwen3-VL 2B / 4B / 8B Instruct**: Chinese natural-language descriptions. 4B is the balanced default; 2B uses less memory, while 8B generally offers better detail.

- **JoyCaption Beta One（默认）**：本版本支持的最新 JoyCaption 官方版本，适合动漫理解和英文逗号分隔 booru tags。
- **JoyCaption Alpha Two**：较早的官方版本，用于输出风格对比和兼容需求。
- **Qwen3-VL 2B / 4B / 8B Instruct**：生成中文自然语言描述。4B 是均衡默认项；2B 更省显存，8B 通常细节更好。

Both models are selected by default, but they are not kept resident simultaneously on low-memory GPUs. The application loads one model for the whole batch, releases it, and then loads the other. After a 5-image review, the already-loaded Qwen model is reused for the Qwen batch before JoyCaption is loaded. The final file order remains JoyCaption tags first, then the Qwen3-VL description.

两个模型默认都会选中，但在显存较小的显卡上不会同时常驻。程序会让一个模型完成整批图片后释放，再加载另一个模型。完成 5 图审查后，会直接复用已经加载的 Qwen 执行中文描述，再加载 JoyCaption；最终文件仍保持 JoyCaption tags 在前、Qwen 中文描述在后的顺序。

## Model Storage / 模型存储

On first launch, select a model storage folder on a non-system disk with sufficient free space. The application redirects Hugging Face downloads and caches into that folder. Change it later under **Settings > Auto-captioning models directory**. Existing complete models are detected automatically.

首次启动时，请在空间充足的非系统盘上选择模型存放目录。程序会将 Hugging Face 下载与缓存重定向到该目录；之后可在 **设置 > 自动打标模型目录** 中修改。目录内已有的完整模型会被自动识别。

## Interface / 界面

- **Load folder** opens a dataset directory. **Reload image** rereads the current image pixels and regenerates its thumbnail without rescanning the directory.
- Languages: English, Simplified Chinese, Traditional Chinese, French, Dutch, German, Spanish, and Persian. Restart after changing language; Persian uses right-to-left layout.
- Themes: Dark (default), Light, Eye care, and Colorblind-friendly. Theme changes apply immediately.

- **加载文件夹**：加载整个数据集目录。
- **重新加载图像**：重新读取当前图片像素并刷新缩略图，不重新扫描整个目录。
- 界面语言：English、简体中文、繁体中文、法语、荷兰语、德语、西班牙语和波斯语。切换语言后请重启；波斯语使用从右到左布局。
- 主题：暗蓝（默认）、明亮、护眼、色盲友好。主题切换即时生效。

## Notes / 注意事项

- A CUDA GPU is strongly recommended. 4-bit quantization reduces VRAM use and requires a compatible NVIDIA environment.
- The application detects the maximum GPU VRAM before model selection. As a conservative rule, GPUs below 10 GB use Qwen3-VL-2B, 10–18 GB use 4B, and 18 GB or more can use 8B. An 8 GB GPU is supported with 2B and sequential model loading.
- Use **Clear loaded models** in the right panel after experiments or a canceled job to release the model references and CUDA cache. This is especially useful when repeatedly captioning small batches.
- Keep image and `.txt` base names identical. Back up important datasets before large batch operations.
- LoRA Dataset Captioner - PAseer is distributed under GPL-3.0 and is based on the open-source TagGUI project.

- 强烈建议使用 CUDA GPU。4-bit 量化可降低显存占用，但需要兼容的 NVIDIA 环境。
- 程序会在选择模型前检测最大 GPU 显存：低于 10GB 默认使用 Qwen3-VL-2B，10～18GB 使用 4B，18GB 以上才建议 8B。8GB 显卡可以通过 2B 与模型顺序加载正常使用。
- 多次实验或取消任务后，可以点击右侧 **清除已加载模型**，释放模型引用和 CUDA 缓存；反复处理小批量图片时尤其有用。
- 图片与 `.txt` 文件的主文件名应一致。执行大批量操作前请备份重要数据集。
- LoRA Dataset Captioner - PAseer 基于开源 TagGUI 项目，并按 GPL-3.0 许可证发布。

## Links / 链接

- Original TagGUI / 原版 TagGUI: https://github.com/jhc13/taggui
- LoRA Dataset Captioner - PAseer: https://github.com/NBSTpeterhill/lora-dataset-captioner-paseer
- Maintainer / 维护者: https://github.com/NBSTpeterhill
