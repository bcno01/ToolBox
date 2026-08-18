"""音声・動画ファイルをffmpeg経由で変換するロジック"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()

AUDIO_OUTPUT_FORMATS = ["mp3", "wav", "flac", "aac", "ogg", "m4a"]
LOSSY_FORMATS = {"mp3", "aac", "ogg", "m4a"}
VIDEO_OUTPUT_FORMATS = ["mp4", "mov", "mkv", "webm"]

SAMPLE_RATES = ["変更しない", "22050", "44100", "48000", "96000"]
BITRATES = ["128k", "192k", "256k", "320k"]

# wav/flacなど可逆フォーマットで選べるビット深度（コーデックの対応範囲がフォーマットごとに違う）
BIT_DEPTHS = {
    "wav": ["16bit", "24bit", "32bit float"],
    "flac": ["16bit", "24bit"],
}
_WAV_CODECS = {"16bit": "pcm_s16le", "24bit": "pcm_s24le", "32bit float": "pcm_f32le"}
_FLAC_SAMPLE_FMTS = {"16bit": ("s16", None), "24bit": ("s32", "24")}

# Windows でffmpeg実行時に黒いコンソール窓が一瞬表示されるのを防ぐ
_CREATE_NO_WINDOW = 0x08000000


class ConversionError(Exception):
    pass


def _no_window_kwargs() -> dict:
    if sys.platform == "win32":
        return {"creationflags": _CREATE_NO_WINDOW}
    return {}


def build_ffmpeg_command(
    input_path: Path,
    output_path: Path,
    sample_rate: str,
    bitrate: str,
    bit_depth: str | None = None,
) -> list[str]:
    cmd = [FFMPEG_PATH, "-y", "-i", str(input_path), "-vn"]

    if sample_rate != "変更しない":
        cmd += ["-ar", sample_rate]

    output_format = output_path.suffix.lstrip(".").lower()
    if output_format in LOSSY_FORMATS:
        cmd += ["-b:a", bitrate]
    elif bit_depth and output_format in BIT_DEPTHS:
        if output_format == "wav":
            cmd += ["-acodec", _WAV_CODECS[bit_depth]]
        elif output_format == "flac":
            sample_fmt, bits_per_raw = _FLAC_SAMPLE_FMTS[bit_depth]
            cmd += ["-sample_fmt", sample_fmt]
            if bits_per_raw:
                cmd += ["-bits_per_raw_sample", bits_per_raw]

    cmd.append(str(output_path))
    return cmd


def _run_ffmpeg(cmd: list[str]) -> None:
    result = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", **_no_window_kwargs(),
    )
    if result.returncode != 0:
        raise ConversionError(result.stdout)


def convert_file(
    input_path: Path,
    output_dir: Path,
    output_format: str,
    sample_rate: str,
    bitrate: str,
    bit_depth: str | None = None,
) -> Path:
    output_path = output_dir / f"{input_path.stem}.{output_format}"
    cmd = build_ffmpeg_command(input_path, output_path, sample_rate, bitrate, bit_depth)
    _run_ffmpeg(cmd)
    return output_path


def convert_video(input_path: Path, output_dir: Path, output_format: str) -> Path:
    output_path = output_dir / f"{input_path.stem}.{output_format}"
    _run_ffmpeg([FFMPEG_PATH, "-y", "-i", str(input_path), str(output_path)])
    return output_path


def convert_to_gif(input_path: Path, output_dir: Path) -> Path:
    output_path = output_dir / f"{input_path.stem}.gif"
    _run_ffmpeg([
        FFMPEG_PATH, "-y", "-i", str(input_path),
        "-vf", "fps=10,scale=480:-1:flags=lanczos",
        str(output_path),
    ])
    return output_path
