"""Command-line interface for ffmpeg-broadcast-mastering."""

import argparse
import json
import sys
from typing import List, Optional

from .models import BroadcastMasteringSpec, LoudnessTarget, SidechainConfig, SfxCue
from .runner import TwoPassMasteringRunner


def _parse_sfx_arg(raw: str, input_index: int) -> tuple[str, SfxCue]:
    """Parse `path@timestamp_sec[@gain_db]` into `(path, SfxCue)`."""
    parts = raw.split("@")
    if len(parts) not in (2, 3):
        raise ValueError(f"Invalid --sfx format {raw!r}; expected path@timestamp_sec[@gain_db].")
    path = parts[0]
    ts = float(parts[1])
    gain = float(parts[2]) if len(parts) == 3 else -6.0
    return path, SfxCue(input_index=input_index, timestamp_sec=ts, gain_db=gain)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ffmpeg-broadcast-mastering",
        description="Two-pass EBU R128 (-14 LUFS) broadcast mastering and sidechain ducking compiler.",
    )
    parser.add_argument("--video", default=None, help="Optional base video input path.")
    parser.add_argument("--voice", required=True, help="Voiceover audio input path.")
    parser.add_argument("--music", default=None, help="Optional background music bed input path.")
    parser.add_argument("--overlay", default=None, help="Optional RGBA video overlay input path.")
    parser.add_argument(
        "--sfx",
        action="append",
        default=[],
        help="Optional SFX cue formatted as path@timestamp_sec[@gain_db]. Repeatable.",
    )
    parser.add_argument("--output", required=True, help="Output master path (.mp4 or .m4a).")
    parser.add_argument("--width", type=int, default=1920, help="Output video width (even).")
    parser.add_argument("--height", type=int, default=1080, help="Output video height (even).")
    parser.add_argument("--fps", type=int, default=60, help="Output constant frame rate.")
    parser.add_argument("--target-lufs", type=float, default=-14.0, help="EBU R128 integrated target (LUFS).")
    parser.add_argument("--true-peak", type=float, default=-1.5, help="EBU R128 true peak ceiling (dBTP).")
    parser.add_argument("--lra", type=float, default=11.0, help="EBU R128 loudness range target (LU).")
    parser.add_argument("--bgm-gain-db", type=float, default=-14.0, help="Pre-ducking music bed gain in dB.")
    parser.add_argument("--encoder", choices=("libx264", "nvenc", "videotoolbox"), default="libx264")
    parser.add_argument("--ffmpeg-bin", default="ffmpeg", help="Path to ffmpeg executable.")
    parser.add_argument("--dry-run", action="store_true", help="Print compiled commands without running FFmpeg.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    inputs: List[str] = []
    video_idx: Optional[int] = None
    if args.video:
        video_idx = len(inputs)
        inputs.append(args.video)

    voice_idx = len(inputs)
    inputs.append(args.voice)

    music_idx: Optional[int] = None
    if args.music:
        music_idx = len(inputs)
        inputs.append(args.music)

    overlay_idx: Optional[int] = None
    if args.overlay:
        if video_idx is None:
            parser.error("--overlay requires --video.")
        overlay_idx = len(inputs)
        inputs.append(args.overlay)

    sfx_cues: List[SfxCue] = []
    for raw_sfx in args.sfx:
        sfx_path, cue = _parse_sfx_arg(raw_sfx, input_index=len(inputs))
        inputs.append(sfx_path)
        sfx_cues.append(cue)

    spec = BroadcastMasteringSpec(
        width=args.width,
        height=args.height,
        fps=args.fps,
        video_input_idx=video_idx,
        voice_input_idx=voice_idx,
        music_input_idx=music_idx,
        overlay_input_idx=overlay_idx,
        sidechain=SidechainConfig(music_base_gain_db=args.bgm_gain_db),
        loudness=LoudnessTarget(
            integrated_lufs=args.target_lufs,
            true_peak_dbtp=args.true_peak,
            lra_lu=args.lra,
        ),
        sfx_cues=sfx_cues,
    )

    runner = TwoPassMasteringRunner(ffmpeg_bin=args.ffmpeg_bin)
    plan = runner.run(
        inputs=inputs,
        output_path=args.output,
        spec=spec,
        encoder=args.encoder,
        dry_run=args.dry_run,
    )

    summary = {
        "dry_run": plan.dry_run,
        "output": args.output,
        "target_lufs": spec.loudness.integrated_lufs,
        "true_peak_dbtp": spec.loudness.true_peak_dbtp,
        "measured_input_lufs": (
            plan.measured_target.measurement.input_i
            if plan.measured_target and plan.measured_target.measurement
            else None
        ),
        "output_lufs": plan.output_lufs,
        "pass1_command": plan.pass1_command,
        "pass2_command": plan.pass2_command,
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
