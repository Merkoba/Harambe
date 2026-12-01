# Standard
from pathlib import Path
from collections.abc import Callable
from subprocess import CompletedProcess, TimeoutExpired

# Libraries
from werkzeug.datastructures import FileStorage

# Modules
import utils
from config import config
from magic_procs import AUDIO_FORMATS, IMAGE_FORMATS, VIDEO_FORMATS


SAMPLE_EXTS = ("jpg", "mp3", "txt", "png", "webp", "gif")


def input_args(
    path: Path,
    formats: tuple[str, ...],
    extra: list[str] | None = None,
) -> list[str]:
    """Build hardened ffmpeg input options restricting protocol, demuxer, and frame size."""
    return [
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        ",".join(formats),
        "-max_pixels",
        str(config.sample_max_pixels),
        *(extra or []),
        "-i",
        str(path),
    ]


def probe_duration(path: Path, formats: tuple[str, ...]) -> float:
    """Probe media duration with restricted protocol/demuxer whitelists and timeout."""
    result = utils.run_cmd(
        [
            "ffprobe",
            "-hide_banner",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            ",".join(formats),
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        timeout=config.sample_timeout,
    )

    return float(result.stdout.strip())


def run_ffmpeg(args: list[str], output: Path) -> CompletedProcess[str]:
    """Run ffmpeg non-interactively with bounded threads and timeout."""
    return utils.run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            *args,
            "-threads",
            str(config.sample_threads),
            str(output),
        ],
        timeout=config.sample_timeout,
    )


def sample_exists(path: Path) -> bool:
    samples_dir = utils.samples_dir()
    stem = path.stem
    return any((samples_dir / f"{stem}.{ext}").is_file() for ext in SAMPLE_EXTS)


def make_sample(
    path: Path, files: list[FileStorage], mtype: str, zip_archive: bool
) -> None:
    if sample_exists(path):
        return

    try:
        if zip_archive:
            get_zip_sample(path, files)
        elif mtype.startswith("image"):
            if mtype == "image/gif":
                get_gif_sample(path)
            else:
                get_image_sample(path)
        elif mtype.startswith("video"):
            get_video_sample(path)
        elif mtype.startswith("audio"):
            get_audio_sample(path)
        elif utils.is_text_file(path):
            get_text_sample(path)
        else:
            get_application_sample(path, files)
    except Exception:
        try:
            utils.error("Failed to get sample #1")

            if utils.is_text_file(path):
                get_text_sample(path)
        except Exception:
            utils.error("Failed to get sample #2")


def get_video_sample(path: Path) -> None:
    sample_name = f"{path.stem}.jpg"
    sample_path = utils.samples_dir() / Path(sample_name)

    # Ensure the samples directory exists
    utils.samples_dir().mkdir(parents=True, exist_ok=True)

    probe_timed_out = False

    try:
        duration = probe_duration(path, VIDEO_FORMATS)

        # For very short videos or single-frame videos, use the first frame
        time_str = "0" if duration < 0.1 else str(duration / 2)
    except TimeoutExpired:
        probe_timed_out = True
        time_str = "0"
    except Exception:
        # If duration can't be determined, default to the first frame
        time_str = "0"

    tw = config.sample_width
    th = config.sample_height
    tc = config.sample_color or "black"
    scale = f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:({tw}-iw)/2:({th}-ih)/2:color={tc}"
    quality = str(config.sample_quality_image)

    # Try multiple strategies to extract a frame, starting with the most likely to succeed
    methods: list[Callable[[], CompletedProcess[str]]] = [
        # Standard approach with timestamp
        lambda: run_ffmpeg(
            [
                *input_args(path, VIDEO_FORMATS, ["-ss", time_str]),
                "-vframes",
                "1",
                "-vf",
                scale,
                "-q:v",
                quality,
                "-an",
            ],
            sample_path,
        ),
        # First frame without timestamp
        lambda: run_ffmpeg(
            [
                *input_args(path, VIDEO_FORMATS),
                "-vframes",
                "1",
                "-vf",
                scale,
                "-q:v",
                quality,
                "-an",
            ],
            sample_path,
        ),
        # Simplest approach - first frame with minimal options
        lambda: run_ffmpeg(
            [
                *input_args(path, VIDEO_FORMATS, ["-ss", "0"]),
                "-vframes",
                "1",
                "-f",
                "image2",
            ],
            sample_path,
        ),
        # More robust approach for problematic videos
        lambda: run_ffmpeg(
            [
                *input_args(path, VIDEO_FORMATS),
                "-vf",
                f"thumbnail,{scale}",
                "-q:v",
                quality,
                "-frames:v",
                "1",
            ],
            sample_path,
        ),
    ]

    if not probe_timed_out:
        for method in methods:
            try:
                method()
            except TimeoutExpired:
                # Avoid stacking repeated timeouts on a single hung file
                sample_path.unlink(missing_ok=True)
                break
            except Exception:
                sample_path.unlink(missing_ok=True)
                continue

            # Check if file was actually created
            if sample_path.exists() and (sample_path.stat().st_size > 0):
                return

            sample_path.unlink(missing_ok=True)

    # Ultimate fallback - create a solid color image without reading the upload
    try:
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={tc}:s={tw}x{th}",
                "-frames:v",
                "1",
            ],
            sample_path,
        )
    except Exception:
        sample_path.unlink(missing_ok=True)


def get_image_sample(path: Path) -> None:
    sample_name = f"{path.stem}.jpg"
    sample_path = utils.samples_dir() / Path(sample_name)
    utils.samples_dir().mkdir(parents=True, exist_ok=True)
    tw = config.sample_width
    th = config.sample_height
    tc = config.sample_color or "black"
    scale = f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:({tw}-iw)/2:({th}-ih)/2:color={tc}"
    quality = str(config.sample_quality_image)

    try:
        run_ffmpeg(
            [
                *input_args(path, IMAGE_FORMATS),
                "-frames:v",
                "1",
                "-vf",
                scale,
                "-q:v",
                quality,
            ],
            sample_path,
        )
    except Exception:
        sample_path.unlink(missing_ok=True)
        raise


def get_gif_sample(path: Path) -> None:
    sample_name = f"{path.stem}.jpg"
    sample_path = utils.samples_dir() / Path(sample_name)
    utils.samples_dir().mkdir(parents=True, exist_ok=True)
    tw = config.sample_width
    th = config.sample_height
    tc = config.sample_color or "black"
    scale = f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:({tw}-iw)/2:({th}-ih)/2:color={tc}"
    quality = str(config.sample_quality_image)

    try:
        run_ffmpeg(
            [
                *input_args(path, IMAGE_FORMATS),
                "-vframes",
                "1",
                "-vf",
                scale,
                "-q:v",
                quality,
            ],
            sample_path,
        )
    except Exception:
        sample_path.unlink(missing_ok=True)
        raise


def get_audio_sample(path: Path) -> None:
    sample_name = f"{path.stem}.mp3"
    sample_path = utils.samples_dir() / Path(sample_name)
    utils.samples_dir().mkdir(parents=True, exist_ok=True)
    duration = probe_duration(path, AUDIO_FORMATS)
    sample_duration = min(10.0, duration)
    quality = str(config.sample_quality_audio)

    try:
        run_ffmpeg(
            [
                *input_args(path, AUDIO_FORMATS),
                "-vn",
                "-t",
                str(sample_duration),
                "-acodec",
                "libmp3lame",
                "-q:a",
                quality,
            ],
            sample_path,
        )
    except Exception:
        sample_path.unlink(missing_ok=True)
        raise


def get_text_sample(path: Path) -> None:
    sample_name = f"{path.stem}.txt"
    sample_path = utils.samples_dir() / Path(sample_name)
    max_bytes = config.sample_text_bytes

    with path.open("r", encoding="utf-8", errors="replace") as file:
        sample_content = file.read(max_bytes)

    sample_path.write_text(sample_content, encoding="utf-8")


def get_zip_sample(path: Path, files: list[FileStorage]) -> None:
    lines = []

    for file in files:
        filename = Path(file.filename or "unknown").name
        line = filename

        try:
            size = 0

            if hasattr(file, "content_length") and file.content_length is not None:
                size = file.content_length

            if (size == 0) and hasattr(file, "stream"):
                try:
                    current_pos = file.stream.tell()

                    if hasattr(file.stream, "seekable") and file.stream.seekable():
                        file.stream.seek(0, 2)
                        size = file.stream.tell()
                        file.stream.seek(current_pos)
                except Exception:
                    pass

            if size > 0:
                if size < 1024:
                    size_str = f"{size} b"
                elif size < 1024 * 1024:
                    size_str = f"{size / 1024:.1f} kb"
                elif size < 1024 * 1024 * 1024:
                    size_str = f"{size / (1024 * 1024):.1f} mb"
                elif size < 1024 * 1024 * 1024 * 1024:
                    size_str = f"{size / (1024 * 1024 * 1024):.1f} gb"
                else:
                    size_str = f"{size / (1024 * 1024 * 1024 * 1024):.1f} tb"

                line = f"{filename} | {size_str}"
        except Exception as e:
            utils.error(e)

        lines.append(line)

    sample = "\n".join(lines)
    sample = sample[: config.sample_zip_chars].strip()
    sample_name = f"{path.stem}.txt"
    sample_path = utils.samples_dir() / Path(sample_name)
    sample_path.write_text(sample)


def get_application_sample(path: Path, files: list[FileStorage]) -> None:
    names = []

    for file in files:
        filename = Path(file.filename or "unknown").name
        names.append(filename)

    sample = "\n".join(names)
    sample_name = f"{path.stem}.txt"
    sample_path = utils.samples_dir() / Path(sample_name)
    sample_path.write_text(sample)


def save_presample(path: Path, presample: bytes, presample_ext: str) -> None:
    sample_name = f"{path.stem}.{presample_ext}"
    sample_path = utils.samples_dir() / Path(sample_name)
    sample_path.write_bytes(presample)
