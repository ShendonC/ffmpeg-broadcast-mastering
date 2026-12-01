"""Deterministic FFmpeg filtergraph and command compiler."""

from typing import List, Sequence

from .loudness import build_loudnorm_filter
from .models import BroadcastMasteringSpec, SidechainConfig, VocalChainConfig


class BroadcastFiltergraphCompiler:
    """Builds injection-safe FFmpeg `-filter_complex` graphs and CLI argument lists."""

    @staticmethod
    def build_vocal_dsp_chain(
        input_pad: str,
        output_pad: str,
        config: VocalChainConfig = VocalChainConfig(),
    ) -> str:
        """Build vocal DSP chain: 80Hz high-pass, surgical EQ, compressor, and ceiling limiter."""
        config.validate()
        filters = [
            f"highpass=f={config.highpass_hz:g}:poles={config.highpass_poles}",
            (
                f"equalizer=f={config.mud_cut_hz:g}:width_type=q:"
                f"width={config.mud_cut_q:g}:g={config.mud_cut_gain_db:.1f}"
            ),
            (
                f"equalizer=f={config.presence_hz:g}:width_type=q:"
                f"width={config.presence_q:g}:g={config.presence_gain_db:.1f}"
            ),
            (
                f"acompressor=threshold={config.comp_threshold_db:g}dB:"
                f"ratio={config.comp_ratio:g}:attack={config.comp_attack_ms:g}:"
                f"release={config.comp_release_ms:g}:makeup={config.comp_makeup_db:g}dB"
            ),
            f"alimiter=limit={config.limiter_limit:g}:level=disabled",
        ]
        return f"[{input_pad}]{','.join(filters)}[{output_pad}]"

    @staticmethod
    def build_sidechain_ducking_nodes(
        music_pad: str,
        sidechain_key_pad: str,
        output_pad: str,
        config: SidechainConfig = SidechainConfig(),
    ) -> List[str]:
        """Build BGM pre-filtering and dynamic sidechain ducking keyed by voiceover."""
        config.validate()
        return [
            (
                f"[{music_pad}]volume={config.music_base_gain_db:.1f}dB,"
                f"highpass=f={config.music_highpass_hz:g},"
                f"lowpass=f={config.music_lowpass_hz:g}[bgm_pre]"
            ),
            (
                f"[bgm_pre][{sidechain_key_pad}]sidechaincompress="
                f"threshold={config.threshold:g}:"
                f"ratio={config.ratio:.1f}:"
                f"attack={config.attack_ms:g}:"
                f"release={config.release_ms:g}[{output_pad}]"
            ),
        ]

    @classmethod
    def compile_audio_filtergraph(cls, spec: BroadcastMasteringSpec) -> str:
        """Compile the audio-only mastering filtergraph ending at `[a_out]`."""
        spec.validate()
        nodes: List[str] = []

        nodes.append(
            cls.build_vocal_dsp_chain(
                f"{spec.voice_input_idx}:a",
                "vo_clean",
                spec.vocal_chain,
            )
        )

        mix_inputs: List[str] = []
        if spec.music_input_idx is not None:
            nodes.append("[vo_clean]asplit=2[vo_sc][vo_mix]")
            nodes.extend(
                cls.build_sidechain_ducking_nodes(
                    music_pad=f"{spec.music_input_idx}:a",
                    sidechain_key_pad="vo_sc",
                    output_pad="bgm_ducked",
                    config=spec.sidechain,
                )
            )
            mix_inputs.extend(["[vo_mix]", "[bgm_ducked]"])
        else:
            mix_inputs.append("[vo_clean]")

        for idx, cue in enumerate(spec.sfx_cues):
            delay_ms = max(0, int(round(cue.timestamp_sec * 1000.0)))
            pad_name = f"sfx_{idx}"
            nodes.append(
                f"[{cue.input_index}:a]volume={cue.gain_db:.1f}dB,"
                f"adelay={delay_ms}|{delay_ms}[{pad_name}]"
            )
            mix_inputs.append(f"[{pad_name}]")

        if len(mix_inputs) > 1:
            nodes.append(
                f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:"
                f"duration=first:dropout_transition=0:normalize=0[a_pre_lu]"
            )
            pre_lu_pad = "a_pre_lu"
        else:
            pre_lu_pad = mix_inputs[0].strip("[]")

        loudnorm_expr = build_loudnorm_filter(spec.loudness)
        nodes.append(f"[{pre_lu_pad}]{loudnorm_expr},aresample={spec.sample_rate}[a_out]")
        return ";".join(nodes)

    @classmethod
    def compile_filter_complex(cls, spec: BroadcastMasteringSpec) -> str:
        """Compile the full video + audio filtergraph (or audio-only if `video_input_idx is None`)."""
        spec.validate()
        nodes: List[str] = []

        if spec.video_input_idx is not None:
            base_vid = (
                f"[{spec.video_input_idx}:v]fps={spec.fps},"
                f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=decrease,"
                f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2:color=black,"
                f"setsar=1,format=yuv420p"
            )
            if spec.overlay_input_idx is not None:
                nodes.append(f"{base_vid}[v_base]")
                nodes.append(
                    f"[{spec.overlay_input_idx}:v]fps={spec.fps},scale={spec.width}:{spec.height}[v_overlay]"
                )
                nodes.append("[v_base][v_overlay]overlay=0:0:format=auto,format=yuv420p[v_out]")
            else:
                nodes.append(f"{base_vid}[v_out]")

        nodes.append(cls.compile_audio_filtergraph(spec))
        return ";".join(nodes)

    @classmethod
    def build_pass1_analysis_command(
        cls,
        inputs: Sequence[str],
        spec: BroadcastMasteringSpec,
        ffmpeg_bin: str = "ffmpeg",
    ) -> List[str]:
        """Build the Pass-1 EBU R128 loudness measurement command (audio-only, null sink)."""
        if not inputs:
            raise ValueError("At least one input media path is required.")
        audio_graph = cls.compile_audio_filtergraph(
            BroadcastMasteringSpec(
                width=spec.width,
                height=spec.height,
                fps=spec.fps,
                sample_rate=spec.sample_rate,
                video_input_idx=None,
                voice_input_idx=spec.voice_input_idx,
                music_input_idx=spec.music_input_idx,
                overlay_input_idx=None,
                vocal_chain=spec.vocal_chain,
                sidechain=spec.sidechain,
                loudness=spec.loudness.with_measurement(None) if spec.loudness.measurement else spec.loudness,
                sfx_cues=list(spec.sfx_cues),
            )
        )
        cmd = [ffmpeg_bin, "-hide_banner", "-nostats"]
        for inp in inputs:
            cmd.extend(["-i", str(inp)])
        cmd.extend(["-vn", "-filter_complex", audio_graph, "-map", "[a_out]", "-f", "null", "-"])
        return cmd

    @classmethod
    def build_mastering_command(
        cls,
        inputs: Sequence[str],
        output_path: str,
        spec: BroadcastMasteringSpec,
        encoder: str = "libx264",
        audio_bitrate: str = "320k",
        ffmpeg_bin: str = "ffmpeg",
    ) -> List[str]:
        """Build the Pass-2 mastering render command (video + audio, or audio-only)."""
        if not inputs:
            raise ValueError("At least one input media path is required.")
        if not output_path:
            raise ValueError("output_path must be non-empty.")

        filter_complex = cls.compile_filter_complex(spec)
        cmd = [ffmpeg_bin, "-y", "-hide_banner"]
        for inp in inputs:
            cmd.extend(["-i", str(inp)])

        cmd.extend(["-filter_complex", filter_complex])

        if spec.video_input_idx is not None:
            cmd.extend(["-map", "[v_out]", "-map", "[a_out]"])
            if encoder == "nvenc":
                cmd.extend(
                    [
                        "-c:v", "h264_nvenc",
                        "-preset", "p6",
                        "-tune", "hq",
                        "-rc", "vbr",
                        "-cq", "18",
                        "-b:v", "12M",
                        "-maxrate", "18M",
                        "-bufsize", "24M",
                    ]
                )
            elif encoder == "videotoolbox":
                cmd.extend(["-c:v", "h264_videotoolbox", "-b:v", "12M"])
            elif encoder == "libx264":
                cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18"])
            else:
                raise ValueError(f"Unsupported encoder profile: {encoder!r}")
            cmd.extend(["-r", str(spec.fps), "-pix_fmt", "yuv420p"])
        else:
            cmd.extend(["-map", "[a_out]"])

        cmd.extend(
            [
                "-c:a", "aac",
                "-b:a", audio_bitrate,
                "-ar", str(spec.sample_rate),
            ]
        )
        if spec.video_input_idx is not None:
            cmd.extend(["-movflags", "+faststart"])
        cmd.append(str(output_path))
        return cmd
