"""Deterministic FFmpeg filtergraph compiler and two-pass EBU R128 mastering library."""

from .filtergraph import BroadcastFiltergraphCompiler
from .loudness import parse_ebur128_pass1_json, build_loudnorm_filter
from .models import (
    BroadcastMasteringSpec,
    LoudnessMeasurement,
    LoudnessTarget,
    SidechainConfig,
    SfxCue,
    VocalChainConfig,
)
from .runner import MasteringExecutionPlan, TwoPassMasteringRunner

__all__ = [
    "BroadcastFiltergraphCompiler",
    "BroadcastMasteringSpec",
    "LoudnessMeasurement",
    "LoudnessTarget",
    "MasteringExecutionPlan",
    "SfxCue",
    "SidechainConfig",
    "TwoPassMasteringRunner",
    "VocalChainConfig",
    "build_loudnorm_filter",
    "parse_ebur128_pass1_json",
]

__version__ = "1.0.0"
