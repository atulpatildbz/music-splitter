#!/usr/bin/env python3
"""Split an audio file into stems using Demucs."""

import argparse
import sys
from pathlib import Path

from splitter import separate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Input audio file (mp3, wav, flac, ...)")
    parser.add_argument("-o", "--output", type=Path, default=Path("output"), help="Output directory")
    parser.add_argument("-m", "--model", default="htdemucs", help="Demucs model (htdemucs, htdemucs_ft, mdx_extra, ...)")
    parser.add_argument("--two-stems", action="store_true", help="Output only vocals + instrumental instead of all 4 stems")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1

    job_dir = args.output / args.input.stem
    print(f"Writing stems to: {job_dir}")

    def progress(stage: str, pct: float) -> None:
        print(f"  [{pct:5.1f}%] {stage}")

    paths = separate(args.input, job_dir, model_name=args.model, two_stems=args.two_stems, progress_cb=progress)
    for p in paths:
        print(f"Wrote: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
