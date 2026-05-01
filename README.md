# music_splitter

Split songs into vocal/drums/bass/instrument stems using [Demucs](https://github.com/facebookresearch/demucs) (Meta's hybrid transformer separation model). Comes with a CLI and a localhost web app with multi-track waveform playback and per-stem mixing.

## Setup

Requires Python 3.11 (PyTorch doesn't support 3.14 yet) and `ffmpeg`.

```sh
brew install ffmpeg
python3.11 -m venv .venv
.venv/bin/pip install demucs torchcodec soundfile fastapi "uvicorn[standard]" python-multipart
```

First run downloads the pretrained model (~80 MB) to `~/.cache/torch/hub/checkpoints/`.

## Web app

```sh
.venv/bin/python app.py
```

Then open <http://127.0.0.1:8000>. From there you can:

- upload an audio file and pick the model / 2-stem toggle
- watch live progress of the separation
- play the result with one waveform per stem and an independent volume slider
- click any waveform to seek
- revisit any older separation — they all live under `output/<job-id>/`

## CLI

```sh
.venv/bin/python split.py "song.mp3"                # 4 stems
.venv/bin/python split.py "song.mp3" --two-stems    # vocals + instrumental
.venv/bin/python split.py "song.mp3" -m htdemucs_ft # alternate model
```

Output goes to `output/<song-name>/{vocals,drums,bass,other}.wav`.

### CLI options

| Flag | Default | Description |
|---|---|---|
| `-o, --output` | `output` | Output directory |
| `-m, --model` | `htdemucs` | Demucs model: `htdemucs`, `htdemucs_ft` (slower, slightly cleaner), `htdemucs_6s`, `mdx_extra`, `mdx_extra_q` |
| `--two-stems` | off | Output only `vocals.wav` + `instrumental.wav` |

## Notes

- Uses GPU automatically: CUDA, then Apple Silicon MPS, then CPU.
- A 4-minute track separates in ~45s on M-series MPS, a few minutes on CPU.
- `htdemucs` produces 4 stems (vocals, drums, bass, other); `htdemucs_6s` produces 6 (adds piano + guitar).

## Layout

```
splitter.py     # core separation function (shared)
split.py        # CLI
app.py          # FastAPI server
static/         # browser UI (HTML/CSS/JS, no build step)
output/         # all separations live here, one directory per job
```
