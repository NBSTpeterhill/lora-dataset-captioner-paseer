from dataclasses import dataclass
import gc


QWEN_2B = 'Qwen/Qwen3-VL-2B-Instruct'
QWEN_4B = 'Qwen/Qwen3-VL-4B-Instruct'
QWEN_8B = 'Qwen/Qwen3-VL-8B-Instruct'

# Conservative ceilings for a stable 4-bit vision-language workload. They
# leave room for the image processor, CUDA context, and the other model being
# used sequentially on the same GPU.
QWEN_SAFE_VRAM_GB = {
    QWEN_2B: 6.5,
    QWEN_4B: 10.0,
    QWEN_8B: 18.0,
}


@dataclass(frozen=True)
class GpuMemoryInfo:
    max_vram_gb: float
    max_device_index: int
    device_count: int
    device_names: tuple[str, ...]


def get_gpu_memory_info() -> GpuMemoryInfo:
    try:
        import torch
        if not torch.cuda.is_available():
            return GpuMemoryInfo(0.0, 0, 0, ())
        device_count = torch.cuda.device_count()
        memories = []
        names = []
        for index in range(device_count):
            properties = torch.cuda.get_device_properties(index)
            memories.append(properties.total_memory / (1024 ** 3))
            names.append(str(properties.name))
        max_device_index = (max(range(device_count), key=memories.__getitem__)
                            if memories else 0)
        return GpuMemoryInfo(max(memories, default=0.0), max_device_index,
                             device_count, tuple(names))
    except (ImportError, RuntimeError, AttributeError):
        return GpuMemoryInfo(0.0, 0, 0, ())


def get_safe_qwen_model_id(max_vram_gb: float) -> str:
    if max_vram_gb <= 0:
        return QWEN_2B
    if max_vram_gb >= QWEN_SAFE_VRAM_GB[QWEN_8B]:
        return QWEN_8B
    if max_vram_gb >= QWEN_SAFE_VRAM_GB[QWEN_4B]:
        return QWEN_4B
    return QWEN_2B


def qwen_model_fits(model_id: str, max_vram_gb: float) -> bool:
    if max_vram_gb <= 0:
        return True
    return max_vram_gb >= QWEN_SAFE_VRAM_GB.get(model_id, 0.0)


def format_gpu_memory_note(info: GpuMemoryInfo, recommended_model: str) -> str:
    if info.max_vram_gb <= 0:
        return 'GPU VRAM unavailable; CPU mode recommendation: {model}'
    return ('Detected maximum GPU VRAM: {vram:.1f} GB; safe Qwen '
            'recommendation: {model}')


def clear_cuda_memory() -> None:
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except (ImportError, RuntimeError):
        pass
