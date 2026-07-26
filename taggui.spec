# -*- mode: python ; coding: utf-8 -*-

datas = [('clip-vit-base-patch32', 'clip-vit-base-patch32'),
         ('images', 'images'),
         ('styles', 'styles'),
         ('HELP.md', '.'),
         ('README.md', '.'),
         ('NOTICE.md', '.'),
         ('LICENSE', '.')]
hiddenimports = [
    'transformers.models.qwen3_vl',
]

# These are optional training/export backends discovered by Transformers and
# PyTorch. This application only performs local inference, so collecting them
# makes the Windows build extremely slow and can crash isolated imports.
excludes = [
    'deepspeed',
    'triton',
    'onnx',
    'onnxruntime',
    'tensorflow',
    'tensorflow_probability',
    'tensorboard',
    'jax',
    'jaxlib',
    'flax',
    'keras',
    'pygame',
    'flash_attn',
    'xformers',
    'cv2',
    'av',
    'imageio',
    'imageio_ffmpeg',
    'cupy',
    'cupyx',
    'kornia',
    'numba',
    'llvmlite',
    'pyarrow',
    'pandas',
    'scipy',
    'sklearn',
    'matplotlib',
    'diffusers',
    'peft',
    'auto_gptq',
    'pytorch_lightning',
    'lightning',
    'lightning_fabric',
    'torchmetrics',
    'torchaudio',
    'wandb',
    'gradio',
    'datasets',
]

block_cipher = None


a = Analysis(
    ['taggui/run_gui.py'],
    pathex=['taggui'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    # Transformers 4.57 scans model source files through module.__file__.
    # Loading it from PYZ makes that path end in a non-existent .pyc file.
    module_collection_mode={'transformers': 'py'},
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='LoRA-Dataset-Captioner-PAseer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['images/icon.ico'],
    contents_directory='_taggui',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='LoRA-Dataset-Captioner-PAseer',
)
