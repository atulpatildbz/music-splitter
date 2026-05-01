"""Core stem-separation logic, shared by the CLI and the web app."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import torch
from demucs import apply as demucs_apply
from demucs.apply import apply_model
from demucs.audio import AudioFile, save_audio
from demucs.pretrained import get_model

ProgressCb = Optional[Callable[[str, float], None]]


def get_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class _ProgressTqdm:
    """Drop-in replacement for tqdm.tqdm that reports % via a callback."""

    def __init__(self, on_step: Callable[[float], None]):
        self.on_step = on_step

    def __call__(self, iterable, **_kwargs):
        items = list(iterable)
        total = max(1, len(items))
        for i, item in enumerate(items):
            self.on_step(i / total)
            yield item
        self.on_step(1.0)


def separate(
    input_path: Path,
    output_dir: Path,
    model_name: str = "htdemucs",
    two_stems: bool = False,
    progress_cb: ProgressCb = None,
) -> list[Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    def report(stage: str, pct: float) -> None:
        if progress_cb:
            progress_cb(stage, pct)

    device = get_device()
    report("loading model", 5)

    model = get_model(model_name)
    model.to(device)
    model.eval()

    report("loading audio", 10)
    sr = model.samplerate
    wav = AudioFile(input_path).read(streams=0, samplerate=sr, channels=model.audio_channels)

    ref = wav.mean(0)
    wav_norm = (wav - ref.mean()) / ref.std()

    report("separating", 15)

    def on_segment(frac: float) -> None:
        report("separating", 15 + frac * 75)

    original_tqdm = demucs_apply.tqdm.tqdm
    demucs_apply.tqdm.tqdm = _ProgressTqdm(on_segment)
    try:
        with torch.no_grad():
            sources = apply_model(
                model, wav_norm[None], device=device, progress=True, split=True, overlap=0.25
            )[0]
    finally:
        demucs_apply.tqdm.tqdm = original_tqdm

    sources = sources * ref.std() + ref.mean()

    report("saving stems", 92)

    sources_dict = dict(zip(model.sources, sources))
    output_paths: list[Path] = []

    if two_stems:
        vocals = sources_dict["vocals"]
        instrumental = sum(v for k, v in sources_dict.items() if k != "vocals")
        for name, audio in [("vocals", vocals), ("instrumental", instrumental)]:
            path = output_dir / f"{name}.wav"
            save_audio(audio, str(path), sr)
            output_paths.append(path)
    else:
        for name, audio in sources_dict.items():
            path = output_dir / f"{name}.wav"
            save_audio(audio, str(path), sr)
            output_paths.append(path)

    report("done", 100)
    return output_paths
