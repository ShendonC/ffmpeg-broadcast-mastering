# ffmpeg-broadcast-mastering

Deterministic Python CLI and zero-dependency standard-library engine for building injection-safe FFmpeg `-filter_complex` mastering graphs with surgical vocal DSP, dynamic sidechain ducking, frame-accurate SFX cues, and two-pass EBU R128 (`-14.0 LUFS` / `-1.5 dBTP`) loudness normalization.

## Architecture

```mermaid
flowchart LR
    V["Voiceover Stem"] --> DSP["Vocal DSP Chain<br/>HPF 80Hz · EQ 240Hz/3.5kHz · Comp · Limiter"]
    DSP --> SPLIT["asplit=2"]
    SPLIT -->|Sidechain Key| SC["sidechaincompress<br/>Attack 15ms · Release 280ms"]
    SPLIT -->|Master Vocal| MIX["amix Master Bus"]
    M["BGM Stem"] --> PRE["Gain -14dB · HPF 45Hz · LPF 16kHz"] --> SC --> MIX
    SFX["SFX Cues (Optional)"] --> DEL["volume + adelay (ms)"] --> MIX
    MIX --> P1["Pass 1: EBU R128 Analysis<br/>loudnorm print_format=json"]
    P1 -->|Parsed Telemetry| P2["Pass 2: Linear Normalization<br/>I=-14.0 LUFS · TP=-1.5 dBTP"]
    P2 --> OUT["Master Output (48kHz AAC / CFR Video)"]
```

## Key Features

- **Surgical Vocal DSP Chain**: 2nd-order 80 Hz rumble filter, 240 Hz mud attenuation, 3.5 kHz clarity boost, transparent compression, and ceiling limiting.
- **Dynamic Sidechain Ducking**: Splits the cleaned vocal bus to key `sidechaincompress` on the background music bed so narration cuts cleanly through without manual keyframes.
- **Frame-Accurate SFX Placement**: Millisecond-precision stereo `adelay` + gain staging summed into the master bus prior to loudness normalization.
- **Two-Pass Linear EBU R128**: Executes an audio-only Pass-1 scan, parses and validates FFmpeg's `loudnorm` JSON telemetry (rejecting silent or corrupted streams), and compiles a Pass-2 `linear=true` mastering pass.
- **Encoder Profiles**: Supports `libx264`, `nvenc` (`h264_nvenc`), and `videotoolbox` (`h264_videotoolbox`), plus audio-only workflows.
- **Zero External Python Dependencies**: Built strictly on Python's standard library (`dataclasses`, `subprocess`, `json`, `re`, `argparse`).

## Quick Start

### Dry-Run Command Inspection (No Media Required)

```bash
python -m ffmpeg_broadcast_mastering \
  --video footage.mp4 \
  --voice voiceover.wav \
  --music music_bed.wav \
  --sfx whoosh.wav@1.25@-5.0 \
  --output master_14lufs.mp4 \
  --dry-run
```

### Live Two-Pass Mastering (Requires `ffmpeg` on `PATH`)

```bash
python -m ffmpeg_broadcast_mastering \
  --video footage.mp4 \
  --voice voiceover.wav \
  --music music_bed.wav \
  --overlay hud_alpha.mov \
  --target-lufs -14.0 \
  --true-peak -1.5 \
  --encoder libx264 \
  --output master_14lufs.mp4
```

### Python Library Usage

```python
from ffmpeg_broadcast_mastering import (
    BroadcastMasteringSpec,
    SfxCue,
    TwoPassMasteringRunner,
)

spec = BroadcastMasteringSpec(
    width=1920,
    height=1080,
    fps=60,
    video_input_idx=0,
    voice_input_idx=1,
    music_input_idx=2,
    sfx_cues=[SfxCue(input_index=3, timestamp_sec=0.35, gain_db=-5.0)],
)

runner = TwoPassMasteringRunner()
plan = runner.run(
    inputs=["footage.mp4", "voiceover.wav", "music_bed.wav", "whoosh.wav"],
    output_path="master_14lufs.mp4",
    spec=spec,
    dry_run=True,
)
print(plan.pass1_command)
```

## Running Tests

All unit tests run completely offline without needing media files or a live `ffmpeg` binary:

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
