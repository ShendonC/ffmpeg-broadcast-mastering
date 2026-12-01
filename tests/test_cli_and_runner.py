"""Offline unit tests for TwoPassMasteringRunner and CLI using mocked subprocess calls."""

import contextlib
import io
import json
import subprocess
import unittest

from ffmpeg_broadcast_mastering.cli import main as cli_main
from ffmpeg_broadcast_mastering.models import BroadcastMasteringSpec
from ffmpeg_broadcast_mastering.runner import TwoPassMasteringRunner

MOCK_PASS1_STDERR = """
[Parsed_loudnorm_0 @ 0x7f0000]
{
    "input_i" : "-18.25",
    "input_tp" : "-3.10",
    "input_lra" : "7.40",
    "input_thresh" : "-28.80",
    "output_i" : "-14.00",
    "output_tp" : "-1.50",
    "output_lra" : "7.10",
    "output_thresh" : "-24.50",
    "normalization_type" : "dynamic",
    "target_offset" : "0.62"
}
"""

MOCK_PASS2_STDERR = """
[Parsed_loudnorm_0 @ 0x7f0001]
{
    "input_i" : "-18.25",
    "input_tp" : "-3.10",
    "input_lra" : "7.40",
    "input_thresh" : "-28.80",
    "output_i" : "-13.98",
    "output_tp" : "-1.51",
    "output_lra" : "7.20",
    "output_thresh" : "-24.48",
    "normalization_type" : "linear",
    "target_offset" : "0.02"
}
"""


class TestRunnerAndCLI(unittest.TestCase):
    def test_two_pass_runner_feeds_pass1_metrics_into_pass2(self) -> None:
        seen_cmds = []

        def fake_executor(cmd):
            seen_cmds.append(cmd)
            if len(seen_cmds) == 1:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=MOCK_PASS1_STDERR)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=MOCK_PASS2_STDERR)

        runner = TwoPassMasteringRunner(executor=fake_executor)
        plan = runner.run(
            inputs=["footage.mp4", "voiceover.wav", "music_bed.wav"],
            output_path="master_14lufs.mp4",
            spec=BroadcastMasteringSpec(),
            encoder="libx264",
            dry_run=False,
        )

        self.assertEqual(len(seen_cmds), 2)
        self.assertIn("-vn", seen_cmds[0])
        self.assertIn("null", seen_cmds[0])
        pass2_filter = seen_cmds[1][seen_cmds[1].index("-filter_complex") + 1]
        self.assertIn("measured_I=-18.25", pass2_filter)
        self.assertIn("linear=true", pass2_filter)
        self.assertEqual(plan.output_lufs, -13.98)
        self.assertFalse(plan.dry_run)

    def test_two_pass_runner_raises_on_pass1_failure(self) -> None:
        def failing_executor(cmd):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="No such file or directory")

        runner = TwoPassMasteringRunner(executor=failing_executor)
        with self.assertRaises(RuntimeError):
            runner.run(
                inputs=["missing.mp4", "voice.wav"],
                output_path="out.mp4",
                spec=BroadcastMasteringSpec(music_input_idx=None),
            )

    def test_cli_dry_run_outputs_valid_json(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(
                [
                    "--video", "footage.mp4",
                    "--voice", "voiceover.wav",
                    "--music", "music_bed.wav",
                    "--sfx", "whoosh.wav@1.25@-5.0",
                    "--output", "master.mp4",
                    "--dry-run",
                ]
            )
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["target_lufs"], -14.0)
        self.assertIn("ffmpeg", payload["pass1_command"][0])
        self.assertIn("master.mp4", payload["pass2_command"][-1])


if __name__ == "__main__":
    unittest.main()
