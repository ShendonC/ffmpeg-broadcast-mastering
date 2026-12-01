"""Unit tests for vocal DSP, sidechain ducking, and full filtergraph compilation."""

import unittest

from ffmpeg_broadcast_mastering.filtergraph import BroadcastFiltergraphCompiler
from ffmpeg_broadcast_mastering.models import (
    BroadcastMasteringSpec,
    LoudnessMeasurement,
    LoudnessTarget,
    SfxCue,
)


class TestFiltergraphCompiler(unittest.TestCase):
    def test_vocal_dsp_chain_contains_expected_stages(self) -> None:
        chain = BroadcastFiltergraphCompiler.build_vocal_dsp_chain("1:a", "vo_clean")
        self.assertTrue(chain.startswith("[1:a]"))
        self.assertTrue(chain.endswith("[vo_clean]"))
        self.assertIn("highpass=f=80:poles=2", chain)
        self.assertIn("equalizer=f=240:width_type=q:width=1.4:g=-2.0", chain)
        self.assertIn("equalizer=f=3500:width_type=q:width=1.2:g=2.5", chain)
        self.assertIn("acompressor=threshold=-18dB:ratio=3.2", chain)
        self.assertIn("alimiter=limit=0.95:level=disabled", chain)

    def test_full_filter_complex_with_overlay_ducking_and_sfx(self) -> None:
        spec = BroadcastMasteringSpec(
            width=1920,
            height=1080,
            fps=60,
            video_input_idx=0,
            voice_input_idx=1,
            music_input_idx=2,
            overlay_input_idx=3,
            loudness=LoudnessTarget(
                integrated_lufs=-14.0,
                true_peak_dbtp=-1.5,
                lra_lu=11.0,
                measurement=LoudnessMeasurement(-17.10, -2.50, 8.40, -27.20, 0.30),
            ),
            sfx_cues=[
                SfxCue(input_index=4, timestamp_sec=0.35, gain_db=-5.0, label="whoosh"),
                SfxCue(input_index=5, timestamp_sec=12.5, gain_db=-4.0, label="hit"),
            ],
        )
        graph = BroadcastFiltergraphCompiler.compile_filter_complex(spec)
        self.assertIn("[v_base][v_overlay]overlay=0:0:format=auto,format=yuv420p[v_out]", graph)
        self.assertIn("[vo_clean]asplit=2[vo_sc][vo_mix]", graph)
        self.assertIn("sidechaincompress=threshold=0.018:ratio=6.0:attack=15:release=280", graph)
        self.assertIn("adelay=350|350[sfx_0]", graph)
        self.assertIn("adelay=12500|12500[sfx_1]", graph)
        self.assertIn("amix=inputs=4:duration=first:dropout_transition=0:normalize=0[a_pre_lu]", graph)
        self.assertIn("loudnorm=I=-14.0:TP=-1.5:LRA=11.0:measured_I=-17.10", graph)
        self.assertIn("linear=true", graph)

    def test_rejects_odd_yuv420p_dimensions(self) -> None:
        spec = BroadcastMasteringSpec(width=1921, height=1080)
        with self.assertRaises(ValueError):
            BroadcastFiltergraphCompiler.compile_filter_complex(spec)

    def test_audio_only_mastering_omits_video_nodes(self) -> None:
        spec = BroadcastMasteringSpec(video_input_idx=None, voice_input_idx=0, music_input_idx=None)
        graph = BroadcastFiltergraphCompiler.compile_filter_complex(spec)
        self.assertNotIn("[v_out]", graph)
        self.assertIn("[vo_clean]loudnorm=I=-14.0:TP=-1.5:LRA=11.0:print_format=json,aresample=48000[a_out]", graph)

    def test_encoder_profiles(self) -> None:
        spec = BroadcastMasteringSpec()
        for enc, expected_codec in (
            ("libx264", "libx264"),
            ("nvenc", "h264_nvenc"),
            ("videotoolbox", "h264_videotoolbox"),
        ):
            cmd = BroadcastFiltergraphCompiler.build_mastering_command(
                inputs=["footage.mp4", "voice.wav", "bgm.wav"],
                output_path="master.mp4",
                spec=spec,
                encoder=enc,
            )
            self.assertIn(expected_codec, cmd)

        with self.assertRaises(ValueError):
            BroadcastFiltergraphCompiler.build_mastering_command(
                inputs=["footage.mp4", "voice.wav"],
                output_path="master.mp4",
                spec=spec,
                encoder="invalid_codec",
            )


if __name__ == "__main__":
    unittest.main()
