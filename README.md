# music_splitter

Split a song into vocal and instrumental stems using [Demucs](https://github.com/facebookresearch/demucs) (Meta's hybrid transformer separation model).

## Setup

Requires Python 3.11 (PyTorch doesn't support 3.14 yet) and `ffmpeg`.

```sh
brew install ffmpeg
python3.11 -m venv .venv
.venv/bin/pip install demucs torchcodec soundfile
```

First run downloads the pretrained model (~80 MB) to `~/.cache/torch/hub/checkpoints/`.

## Usage

```sh
.venv/bin/python split.py "song.mp3"
```

Outputs `output/song - vocals.wav` and `output/song - instrumental.wav`.

### Options

| Flag | Default | Description |
|---|---|---|
| `-o, --output` | `output` | Output directory |
| `-m, --model` | `htdemucs` | Demucs model: `htdemucs`, `htdemucs_ft` (slower, slightly cleaner), `mdx_extra` |

## Notes

- Uses GPU automatically: CUDA, then Apple Silicon MPS, then CPU.
- A 4-minute track separates in ~45s on M-series MPS, a few minutes on CPU.
- Demucs internally separates into 4 stems (vocals/drums/bass/other); this script merges drums+bass+other into a single instrumental track.
