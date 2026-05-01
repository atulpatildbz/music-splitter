#!/usr/bin/env python3
"""Split an audio file into vocals and instrumental stems using Demucs."""

import argparse
import sys
from pathlib import Path

import torch
from demucs.apply import apply_model
from demucs.audio import AudioFile, save_audio
from demucs.pretrained import get_model


def split(input_path: Path, output_dir: Path, model_name: str = "htdemucs") -> None:
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"Using device: {device}")

    print(f"Loading model: {model_name}")
    model = get_model(model_name)
    model.to(device)
    model.eval()

    print(f"Loading audio: {input_path.name}")
    sr = model.samplerate
    wav = AudioFile(input_path).read(streams=0, samplerate=sr, channels=model.audio_channels)

    ref = wav.mean(0)
    wav = (wav - ref.mean()) / ref.std()

    print("Separating (this can take a few minutes on CPU)...")
    with torch.no_grad():
        sources = apply_model(model, wav[None], device=device, progress=True, split=True, overlap=0.25)[0]

    sources = sources * ref.std() + ref.mean()

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem

    sources_dict = dict(zip(model.sources, sources))
    vocals = sources_dict["vocals"]
    instrumental = sum(v for k, v in sources_dict.items() if k != "vocals")

    vocals_path = output_dir / f"{stem} - vocals.wav"
    instr_path = output_dir / f"{stem} - instrumental.wav"
    save_audio(vocals, str(vocals_path), sr)
    save_audio(instrumental, str(instr_path), sr)

    print(f"Wrote: {vocals_path}")
    print(f"Wrote: {instr_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Input audio file (mp3, wav, flac, ...)")
    parser.add_argument("-o", "--output", type=Path, default=Path("output"), help="Output directory")
    parser.add_argument("-m", "--model", default="htdemucs", help="Demucs model name (htdemucs, htdemucs_ft, mdx_extra, ...)")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1

    split(args.input, args.output, args.model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
