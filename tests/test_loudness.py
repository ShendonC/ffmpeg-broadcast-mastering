"""Unit tests for EBU R128 Pass-1 JSON parsing and loudnorm filter generation."""

import unittest

from ffmpeg_broadcast_mastering.loudness import (
    build_loudnorm_filter,
    extract_measured_output_lufs,
    parse_ebur128_pass1_json,
)
from ffmpeg_broadcast_mastering.models import LoudnessMeasurement, LoudnessTarget

SAMPLE_PASS1_STDERR = """
ffmpeg version 7.0 Copyright (c) 2000-2024 the FFmpeg developers
[Parsed_loudnorm_0 @ 000001e4a2b8c100]
{
    "input_i" : "-16.42",
    "input_tp" : "-2.10",
    "input_lra" : "9.80",
    "input_thresh" : "-26.90",
    "output_i" : "-14.00",
    "output_tp" : "-1.50",
    "output_lra" : "8.90",
    "output_thresh" : "-24.45",
    "normalization_type" : "dynamic",
    "target_offset" : "0.45"
}
"""


class TestLoudness(unittest.TestCase):
    def test_parse_valid_pass1_json(self) -> None:
        target = parse_ebur128_pass1_json(SAMPLE_PASS1_STDERR)
        self.assertEqual(target.integrated_lufs, -14.0)
        self.assertEqual(target.true_peak_dbtp, -1.5)
        self.assertIsNotNone(target.measurement)
        assert target.measurement is not None
        self.assertEqual(target.measurement.input_i, -16.42)
        self.assertEqual(target.measurement.input_tp, -2.10)
        self.assertEqual(target.measurement.input_lra, 9.80)
        self.assertEqual(target.measurement.input_thresh, -26.90)
        self.assertEqual(target.measurement.target_offset, 0.45)

    def test_build_pass1_and_pass2_loudnorm_strings(self) -> None:
        pass1 = build_loudnorm_filter(LoudnessTarget())
        self.assertEqual(pass1, "loudnorm=I=-14.0:TP=-1.5:LRA=11.0:print_format=json")

        measured = LoudnessTarget(
            integrated_lufs=-14.0,
            true_peak_dbtp=-1.5,
            lra_lu=11.0,
            measurement=LoudnessMeasurement(-16.42, -2.10, 9.80, -26.90, 0.45),
        )
        pass2 = build_loudnorm_filter(measured)
        self.assertIn("measured_I=-16.42", pass2)
        self.assertIn("measured_TP=-2.10", pass2)
        self.assertIn("offset=0.45", pass2)
        self.assertIn("linear=true", pass2)

    def test_rejects_empty_or_malformed_stderr(self) -> None:
        with self.assertRaises(ValueError):
            parse_ebur128_pass1_json("")
        with self.assertRaises(ValueError):
            parse_ebur128_pass1_json("no json payload here")
        with self.assertRaises(ValueError):
            parse_ebur128_pass1_json('{"input_i": "-inf", "input_tp": "-2.0", "input_lra": "5.0", "input_thresh": "-30.0", "target_offset": "0.0"}')

    def test_rejects_silent_stream(self) -> None:
        silent_json = (
            '{"input_i": "-74.5", "input_tp": "-60.0", "input_lra": "0.0", '
            '"input_thresh": "-84.0", "target_offset": "0.0"}'
        )
        with self.assertRaises(ValueError):
            parse_ebur128_pass1_json(silent_json)

    def test_extract_measured_output_lufs(self) -> None:
        self.assertEqual(extract_measured_output_lufs(SAMPLE_PASS1_STDERR), -14.0)
        self.assertIsNone(extract_measured_output_lufs("unrelated log"))


if __name__ == "__main__":
    unittest.main()
