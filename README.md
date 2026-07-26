# LoRA Dataset Captioner - PAseer

**PAseer Version Beta 0.2**

<img src="images/icon.png" alt="LoRA Dataset Captioner - PAseer icon" width="128">

**启动双击在taggui文件夹的run_gui.py**

An open-source desktop image annotation workspace for LoRA training datasets.
It combines JoyCaption anime/booru tags with Qwen3-VL Chinese natural-language
captions while retaining manual review and sidecar `.txt` editing.

面向 LoRA 训练数据集的开源桌面图片打标工具。项目将 JoyCaption 的动漫、
booru 英文 tags 与 Qwen3-VL 中文自然语言描述结合，并保留人工审查和同名
`.txt` 标注编辑功能。

This repository publishes source code only. It does not contain executable
builds, model weights, user datasets, or proprietary font files.

本仓库仅发布源代码，不包含 EXE、模型权重、用户数据集或商业字体文件。

## Features / 主要功能

- Run JoyCaption and Qwen3-VL in one batch workflow.
- JoyCaption Beta One and Alpha Two presets.
- Qwen3-VL 2B, 4B, and 8B presets with GPU-memory-aware recommendations.
- Chinese natural-language descriptions plus English booru-style tags.
- Optional trigger words, annotation types, and five-image dataset review.
- Sequential model loading and manual model release for lower-VRAM GPUs.
- Folder-based image review, sidecar editing, progress display, and four themes.
- English, Simplified Chinese, Traditional Chinese, French, Dutch, German,
  Spanish, and Persian interface text.

- 一次操作同时执行 JoyCaption 与 Qwen3-VL 双模型打标。
- 支持 JoyCaption Beta One、Alpha Two。
- 支持 Qwen3-VL 2B、4B、8B，并根据显存给出保守建议。
- 同时生成中文自然语言描述与英文 booru tags。
- 支持可选触发词、标注类型和随机五图数据集共性审查。
- 顺序加载模型并提供手动释放功能，兼顾较低显存显卡。
- 支持文件夹审图、同名标注编辑、任务进度和四套主题。
- 提供英语、简体中文、繁体中文、法语、荷兰语、德语、西班牙语和波斯语界面。

## Models / 模型

Model weights are not part of this repository. On first launch, select a model
storage folder on a disk with sufficient free space. Existing complete models
in that folder are detected automatically. New downloads and the Hugging Face
cache remain inside the selected folder.

模型权重不属于本仓库。首次启动时，请在空间充足的磁盘上选择模型存放目录；
目录中已有的完整模型会被自动识别。后续下载和 Hugging Face 缓存均保留在该目录。

Supported presets / 支持的预设：

- `fancyfeast/llama-joycaption-beta-one-hf-llava`
- `fancyfeast/llama-joycaption-alpha-two-hf-llava`
- `Qwen/Qwen3-VL-2B-Instruct`
- `Qwen/Qwen3-VL-4B-Instruct`
- `Qwen/Qwen3-VL-8B-Instruct`

The default Hugging Face endpoint is `https://hf-mirror.com`. Set
`HF_ENDPOINT` before launch to use another endpoint.

默认使用 `https://hf-mirror.com`。如需使用其他端点，请在启动前设置
`HF_ENDPOINT`。

## Development / 开发运行

Requirements / 环境要求：

- Windows 10/11
- Python 3.11 or 3.12
- An NVIDIA CUDA GPU is strongly recommended
- 8 GB VRAM: use Qwen3-VL-2B with 4-bit quantization

Create a virtual environment and install dependencies. A mainland China PyPI
mirror is used below for faster package resolution.

创建虚拟环境并安装依赖。下面使用中国大陆 PyPI 镜像加速依赖解析。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
python taggui/run_gui.py
```

The repository retains `taggui.spec` as a reproducible local packaging recipe,
but compiled applications are not distributed through this repository.

仓库保留 `taggui.spec` 作为本地可复现构建配置，但不通过本仓库分发编译程序。

## Data And Privacy / 数据与隐私

- Images, captions, models, and caches stay on the user's computer.
- `models/`, build output, logs, and local font binaries are ignored by Git.
- `.tagcache/review.json` is temporary and removed after review confirmation or
  cancellation.

- 图片、标注、模型和缓存均保留在用户计算机上。
- `models/`、构建产物、日志和本地字体文件均被 Git 忽略。
- `.tagcache/review.json` 仅供临时审查使用，确认或取消后会自动清理。

## Credits And License / 来源与许可证

LoRA Dataset Captioner - PAseer is based on
[TagGUI 1.34.0](https://github.com/jhc13/taggui). The original project history
and GPL-3.0 license are retained. See [NOTICE.md](NOTICE.md) for attribution and
[HELP.md](HELP.md) for the bilingual user guide.

LoRA Dataset Captioner - PAseer 基于
[TagGUI 1.34.0](https://github.com/jhc13/taggui) 开发，保留原项目历史和
GPL-3.0 许可证。上游归属见 [NOTICE.md](NOTICE.md)，中英文使用说明见
[HELP.md](HELP.md)。

- Maintainer / 维护者: **PAseer / 过客**
- GitHub: <https://github.com/NBSTpeterhill>
- License / 许可证: [GNU GPL-3.0](LICENSE)
