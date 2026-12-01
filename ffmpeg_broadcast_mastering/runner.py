"""Two-pass EBU R128 subprocess orchestrator with dry-run and injectable executor support."""

import subprocess
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

from .filtergraph import BroadcastFiltergraphCompiler
from .loudness import extract_measured_output_lufs, parse_ebur128_pass1_json
from .models import BroadcastMasteringSpec, LoudnessTarget

SubprocessRunner = Callable[[List[str]], subprocess.CompletedProcess]


@dataclass(frozen=True)
class MasteringExecutionPlan:
    """Structured result of planning or running a two-pass mastering job."""

    pass1_command: List[str]
    pass2_command: List[str]
    measured_target: Optional[LoudnessTarget]
    output_lufs: Optional[float]
    dry_run: bool


def _default_subprocess_runner(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


class TwoPassMasteringRunner:
    """Coordinates Pass-1 EBU R128 measurement and Pass-2 linear mastering."""

    def __init__(
        self,
        ffmpeg_bin: str = "ffmpeg",
        executor: Optional[SubprocessRunner] = None,
    ) -> None:
        self.ffmpeg_bin = ffmpeg_bin
        self.executor = executor or _default_subprocess_runner

    def run(
        self,
        inputs: Sequence[str],
        output_path: str,
        spec: BroadcastMasteringSpec,
        encoder: str = "libx264",
        dry_run: bool = False,
    ) -> MasteringExecutionPlan:
        """Execute Pass-1 loudness scan followed by Pass-2 linear render (or plan only on dry_run)."""
        pass1_cmd = BroadcastFiltergraphCompiler.build_pass1_analysis_command(
            inputs=inputs,
            spec=spec,
            ffmpeg_bin=self.ffmpeg_bin,
        )

        if dry_run:
            pass2_cmd = BroadcastFiltergraphCompiler.build_mastering_command(
                inputs=inputs,
                output_path=output_path,
                spec=spec,
                encoder=encoder,
                ffmpeg_bin=self.ffmpeg_bin,
            )
            return MasteringExecutionPlan(
                pass1_command=pass1_cmd,
                pass2_command=pass2_cmd,
                measured_target=spec.loudness if spec.loudness.measurement else None,
                output_lufs=None,
                dry_run=True,
            )

        p1 = self.executor(pass1_cmd)
        if p1.returncode != 0:
            raise RuntimeError(f"FFmpeg Pass-1 loudness analysis failed (exit {p1.returncode}): {p1.stderr}")

        measured_target = parse_ebur128_pass1_json(
            ffmpeg_stderr=p1.stderr,
            target_i=spec.loudness.integrated_lufs,
            target_tp=spec.loudness.true_peak_dbtp,
            target_lra=spec.loudness.lra_lu,
        )

        pass2_spec = BroadcastMasteringSpec(
            width=spec.width,
            height=spec.height,
            fps=spec.fps,
            sample_rate=spec.sample_rate,
            video_input_idx=spec.video_input_idx,
            voice_input_idx=spec.voice_input_idx,
            music_input_idx=spec.music_input_idx,
            overlay_input_idx=spec.overlay_input_idx,
            vocal_chain=spec.vocal_chain,
            sidechain=spec.sidechain,
            loudness=measured_target,
            sfx_cues=list(spec.sfx_cues),
        )
        pass2_cmd = BroadcastFiltergraphCompiler.build_mastering_command(
            inputs=inputs,
            output_path=output_path,
            spec=pass2_spec,
            encoder=encoder,
            ffmpeg_bin=self.ffmpeg_bin,
        )

        p2 = self.executor(pass2_cmd)
        if p2.returncode != 0:
            raise RuntimeError(f"FFmpeg Pass-2 mastering render failed (exit {p2.returncode}): {p2.stderr}")

        return MasteringExecutionPlan(
            pass1_command=pass1_cmd,
            pass2_command=pass2_cmd,
            measured_target=measured_target,
            output_lufs=extract_measured_output_lufs(p2.stderr),
            dry_run=False,
        )
