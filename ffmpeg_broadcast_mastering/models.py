"""Typed configuration dataclasses for broadcast mastering filtergraphs."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class VocalChainConfig:
    """Surgical vocal DSP chain parameters."""

    highpass_hz: float = 80.0
    highpass_poles: int = 2
    mud_cut_hz: float = 240.0
    mud_cut_q: float = 1.4
    mud_cut_gain_db: float = -2.0
    presence_hz: float = 3500.0
    presence_q: float = 1.2
    presence_gain_db: float = 2.5
    comp_threshold_db: float = -18.0
    comp_ratio: float = 3.2
    comp_attack_ms: float = 8.0
    comp_release_ms: float = 120.0
    comp_makeup_db: float = 2.5
    limiter_limit: float = 0.95

    def validate(self) -> None:
        if self.highpass_hz <= 0:
            raise ValueError(f"highpass_hz must be positive, got {self.highpass_hz}")
        if self.highpass_poles not in (1, 2):
            raise ValueError(f"highpass_poles must be 1 or 2, got {self.highpass_poles}")
        if self.comp_ratio < 1.0:
            raise ValueError(f"comp_ratio must be >= 1.0, got {self.comp_ratio}")
        if not (0.0625 <= self.limiter_limit <= 1.0):
            raise ValueError(f"limiter_limit must be in [0.0625, 1.0], got {self.limiter_limit}")


@dataclass(frozen=True)
class SidechainConfig:
    """Dynamic BGM ducking configuration keyed by cleaned voiceover."""

    music_base_gain_db: float = -14.0
    music_highpass_hz: float = 45.0
    music_lowpass_hz: float = 16000.0
    threshold: float = 0.018
    ratio: float = 6.0
    attack_ms: float = 15.0
    release_ms: float = 280.0

    def validate(self) -> None:
        if not (0.000976563 <= self.threshold <= 1.0):
            raise ValueError(f"sidechain threshold out of range: {self.threshold}")
        if not (1.0 <= self.ratio <= 20.0):
            raise ValueError(f"sidechain ratio must be in [1.0, 20.0], got {self.ratio}")
        if self.attack_ms <= 0 or self.release_ms <= 0:
            raise ValueError("sidechain attack_ms and release_ms must be positive")


@dataclass(frozen=True)
class SfxCue:
    """Frame-accurate stereo SFX impulse cue placed via adelay."""

    input_index: int
    timestamp_sec: float
    gain_db: float = -6.0
    label: str = "sfx"

    def validate(self) -> None:
        if self.input_index < 0:
            raise ValueError(f"SfxCue input_index must be >= 0, got {self.input_index}")
        if self.timestamp_sec < 0.0:
            raise ValueError(f"SfxCue timestamp_sec must be >= 0.0, got {self.timestamp_sec}")


@dataclass(frozen=True)
class LoudnessMeasurement:
    """Measured telemetry returned by FFmpeg EBU R128 Pass-1 loudnorm JSON."""

    input_i: float
    input_tp: float
    input_lra: float
    input_thresh: float
    target_offset: float


@dataclass(frozen=True)
class LoudnessTarget:
    """Target loudness parameters for EBU R128 normalization."""

    integrated_lufs: float = -14.0
    true_peak_dbtp: float = -1.5
    lra_lu: float = 11.0
    measurement: Optional[LoudnessMeasurement] = None

    def validate(self) -> None:
        if not (-70.0 <= self.integrated_lufs <= -5.0):
            raise ValueError(f"integrated_lufs must be in [-70.0, -5.0], got {self.integrated_lufs}")
        if not (-9.0 <= self.true_peak_dbtp <= 0.0):
            raise ValueError(f"true_peak_dbtp must be in [-9.0, 0.0], got {self.true_peak_dbtp}")
        if not (1.0 <= self.lra_lu <= 50.0):
            raise ValueError(f"lra_lu must be in [1.0, 50.0], got {self.lra_lu}")

    def with_measurement(self, measurement: LoudnessMeasurement) -> "LoudnessTarget":
        return LoudnessTarget(
            integrated_lufs=self.integrated_lufs,
            true_peak_dbtp=self.true_peak_dbtp,
            lra_lu=self.lra_lu,
            measurement=measurement,
        )


@dataclass
class BroadcastMasteringSpec:
    """Complete video + audio mastering specification."""

    width: int = 1920
    height: int = 1080
    fps: int = 60
    sample_rate: int = 48000
    video_input_idx: Optional[int] = 0
    voice_input_idx: int = 1
    music_input_idx: Optional[int] = 2
    overlay_input_idx: Optional[int] = None
    vocal_chain: VocalChainConfig = field(default_factory=VocalChainConfig)
    sidechain: SidechainConfig = field(default_factory=SidechainConfig)
    loudness: LoudnessTarget = field(default_factory=LoudnessTarget)
    sfx_cues: List[SfxCue] = field(default_factory=list)

    def validate(self) -> None:
        if self.video_input_idx is not None:
            if self.width <= 0 or self.height <= 0 or self.fps <= 0:
                raise ValueError(f"Invalid video dimensions/fps: {self.width}x{self.height} @ {self.fps}fps")
            if self.width % 2 != 0 or self.height % 2 != 0:
                raise ValueError(f"yuv420p requires even dimensions, got {self.width}x{self.height}")
        if self.sample_rate <= 0:
            raise ValueError(f"sample_rate must be positive, got {self.sample_rate}")
        if self.voice_input_idx < 0:
            raise ValueError(f"voice_input_idx must be >= 0, got {self.voice_input_idx}")
        self.vocal_chain.validate()
        self.sidechain.validate()
        self.loudness.validate()
        for cue in self.sfx_cues:
            cue.validate()
