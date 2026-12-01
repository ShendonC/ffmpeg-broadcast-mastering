"""EBU R128 loudness filter compilation and Pass-1 JSON telemetry parsing."""

import json
import math
import re
from typing import Optional

from .models import LoudnessMeasurement, LoudnessTarget

_LOUDNORM_JSON_RE = re.compile(r"\{\s*\"input_i\"\s*:.*?\}", flags=re.S)


def build_loudnorm_filter(target: LoudnessTarget) -> str:
    """Compile an FFmpeg EBU R128 `loudnorm` filter expression.

    When `target.measurement` is present, emits linear two-pass normalization
    parameters using the Pass-1 measurements. Otherwise emits Pass-1 analysis
    mode with `print_format=json`.
    """
    target.validate()
    base = (
        f"loudnorm=I={target.integrated_lufs:.1f}"
        f":TP={target.true_peak_dbtp:.1f}"
        f":LRA={target.lra_lu:.1f}"
    )
    if target.measurement is not None:
        m = target.measurement
        return (
            f"{base}:measured_I={m.input_i:.2f}"
            f":measured_TP={m.input_tp:.2f}"
            f":measured_LRA={m.input_lra:.2f}"
            f":measured_thresh={m.input_thresh:.2f}"
            f":offset={m.target_offset:.2f}"
            f":linear=true:print_format=json"
        )
    return f"{base}:print_format=json"


def parse_ebur128_pass1_json(
    ffmpeg_stderr: str,
    target_i: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
) -> LoudnessTarget:
    """Parse FFmpeg Pass-1 `loudnorm=print_format=json` stderr output.

    Rejects malformed JSON, missing fields, non-finite values, or near-silent
    streams (`input_i <= -70.0 LUFS`).
    """
    if not ffmpeg_stderr or not isinstance(ffmpeg_stderr, str):
        raise ValueError("Empty FFmpeg stderr log; cannot parse EBU R128 Pass-1 telemetry.")

    matches = _LOUDNORM_JSON_RE.findall(ffmpeg_stderr)
    if not matches:
        raise ValueError("No EBU R128 loudnorm JSON block found in FFmpeg stderr output.")

    try:
        payload = json.loads(matches[-1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed EBU R128 loudnorm JSON payload: {exc}") from exc

    required = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    parsed = {}
    for key in required:
        if key not in payload:
            raise ValueError(f"Missing required EBU R128 field '{key}' in loudnorm JSON.")
        try:
            value = float(payload[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric value for '{key}': {payload[key]!r}") from exc
        if not math.isfinite(value):
            raise ValueError(f"Non-finite EBU R128 measurement for '{key}': {value}")
        parsed[key] = round(value, 2)

    if parsed["input_i"] <= -70.0:
        raise ValueError(f"Silent or unusable input stream (input_i={parsed['input_i']} LUFS).")

    measurement = LoudnessMeasurement(
        input_i=parsed["input_i"],
        input_tp=parsed["input_tp"],
        input_lra=parsed["input_lra"],
        input_thresh=parsed["input_thresh"],
        target_offset=parsed["target_offset"],
    )
    target = LoudnessTarget(
        integrated_lufs=target_i,
        true_peak_dbtp=target_tp,
        lra_lu=target_lra,
        measurement=measurement,
    )
    target.validate()
    return target


def extract_measured_output_lufs(ffmpeg_stderr: str) -> Optional[float]:
    """Optionally extract `output_i` from Pass-2 loudnorm JSON telemetry."""
    if not ffmpeg_stderr:
        return None
    matches = _LOUDNORM_JSON_RE.findall(ffmpeg_stderr)
    if not matches:
        return None
    try:
        payload = json.loads(matches[-1])
        val = float(payload["output_i"])
        return round(val, 2) if math.isfinite(val) else None
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
