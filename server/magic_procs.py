from __future__ import annotations

# Standard
import time
import shutil
import tempfile
import threading
from pathlib import Path

# Libraries
from flask import Request
from werkzeug.datastructures import FileStorage

# Modules
from config import config
import utils


# Demuxers ffmpeg may use for each kind of input.
# Never allow playlist/script demuxers (hls, concat, dash, ...): they
# let a crafted upload make ffmpeg read local files or fetch URLs.
IMAGE_FORMATS = (
    "image2",
    "png_pipe",
    "jpeg_pipe",
    "webp_pipe",
    "bmp_pipe",
    "tiff_pipe",
    "qoi_pipe",
    "jpegxl_pipe",
    "psd_pipe",
    "apng",
    "gif",
    "gif_pipe",
    "ico",
    "mov",  # avif / heic
)

AUDIO_FORMATS = (
    "mp3",
    "flac",
    "wav",
    "w64",
    "ogg",
    "aiff",
    "caf",
    "mov",  # m4a / alac
    "matroska",  # mka / webm
    "aac",
    "ac3",
    "eac3",
    "dts",
    "truehd",
    "mlp",
    "loas",
    "wv",
    "ape",
    "tta",
    "tak",
    "shn",
    "amr",
    "au",
    "dsf",
    "mpc",
    "mpc8",
    "asf",  # wma
)

VIDEO_FORMATS = (
    "mov",
    "matroska",
    "avi",
    "asf",
    "flv",
    "mpegts",
    "mpeg",
    "mpegvideo",
    "m4v",
    "h264",
    "hevc",
    "ogg",
    "ivf",
    "obu",
    "nut",
    "rm",
    "mxf",
)


# Concurrency limit for magic jobs (re-reads config so hot reload works)
class JobLimiter:
    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.running = 0

    def acquire(self) -> bool:
        deadline = time.monotonic() + max(0, config.magic_queue_timeout)

        with self.cond:
            while self.running >= max(1, config.magic_max_jobs):
                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    return False

                self.cond.wait(remaining)

            self.running += 1
            return True

    def release(self) -> None:
        with self.cond:
            self.running -= 1
            self.cond.notify()


jobs = JobLimiter()


def do_magic(what: str, files: list[FileStorage]) -> tuple[bytes, str] | None:
    if not jobs.acquire():
        utils.error(f"{what} magic: too many jobs running")
        return None

    try:
        start = time.time()

        if what == "image":
            result = do_image_magic(files[0])
            ext = "jpg"
        elif what == "audio":
            result = do_audio_magic(files[0])
            ext = "mp3"
        elif what == "video":
            result = do_video_magic(files[0])
            ext = "mp4"
        elif what == "album":
            result = do_album_magic(files)
            ext = "mp3"
        elif what == "visual":
            result = do_visual_magic(files)
            ext = "mp4"
        elif what == "gif":
            result = do_gif_magic(files)
            ext = "gif"
        else:
            return None

        end = time.time()
        d = round(end - start, 2)
        utils.log(f"{what} magic took {d} seconds")
    except Exception as e:
        utils.error(e)
        return None
    finally:
        jobs.release()

    if not result:
        return None

    return result, f".{ext}"


def is_image_magic(request: Request, file: FileStorage) -> bool:
    if not utils.get_checkbox(request, "image_magic"):
        return False

    return config.image_magic_enabled and utils.is_image_file(
        file, True, ignore_gif=True
    )


def is_audio_magic(request: Request, file: FileStorage) -> bool:
    if not utils.get_checkbox(request, "audio_magic"):
        return False

    return config.audio_magic_enabled and utils.is_audio_file(file, True)


def is_video_magic(request: Request, file: FileStorage) -> bool:
    if not utils.get_checkbox(request, "video_magic"):
        return False

    return config.video_magic_enabled and utils.is_video_file(file, True)


def is_album_magic(request: Request, files: list[FileStorage]) -> bool:
    if not utils.get_checkbox(request, "album_magic"):
        return False

    if not config.album_magic_enabled:
        return False

    audio_count = 0

    for file in files:
        if utils.is_audio_file(file):
            audio_count += 1
        else:
            return False

    return audio_count > 1


def is_visual_magic(request: Request, files: list[FileStorage]) -> bool:
    if not utils.get_checkbox(request, "visual_magic"):
        return False

    if not config.visual_magic_enabled:
        return False

    img_count = 0
    audio_count = 0

    for file in files:
        if utils.is_image_file(file):
            img_count += 1
        elif utils.is_audio_file(file):
            audio_count += 1
        else:
            return False

    # One or more images (slideshow) plus one or more audio tracks
    return (img_count >= 1) and (audio_count >= 1)


def is_gif_magic(request: Request, files: list[FileStorage]) -> bool:
    if not utils.get_checkbox(request, "gif_magic"):
        return False

    if not config.gif_magic_enabled:
        return False

    img_count = 0

    for file in files:
        if utils.is_image_file(file):
            if utils.is_gif_file(file):
                continue

            img_count += 1
        else:
            return False

    return img_count >= 2


# --- Helpers ---


def temp_dir() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(
        prefix="magic_", dir=config.magic_temp_dir or None
    )


def save(file: FileStorage, path: Path) -> Path:
    # Stream to disk instead of loading the whole upload in memory
    file.stream.seek(0)

    with path.open("wb") as f:
        shutil.copyfileobj(file.stream, f, 1024 * 1024)

    file.stream.seek(0)
    return path


def get_input(
    path: Path, formats: tuple[str, ...], extra: list[str] | None = None
) -> list[str]:
    # Input options apply only to the -i that follows them
    return [
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        ",".join(formats),
        "-max_pixels",
        str(config.magic_max_pixels),
        *(extra or []),
        "-i",
        str(path),
    ]


def ffmpeg(args: list[str], output: Path) -> bytes | None:
    utils.run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            *args,
            "-threads",
            str(config.magic_threads),
            "-y",
            str(output),
        ],
        timeout=config.magic_timeout,
    )

    if (not output.exists()) or (output.stat().st_size == 0):
        return None

    return output.read_bytes()


def fit(w: str, h: str, bg: str) -> str:
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1"
    )


def audio_concat(n: int, out: str) -> str:
    # Normalize every input so files with different codecs,
    # sample rates or channel counts can be joined safely
    norm = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    chains = [f"[{i}:a:0]{norm}[a{i}]" for i in range(n)]
    joined = "".join(f"[a{i}]" for i in range(n))
    return ";".join([*chains, f"{joined}concat=n={n}:v=0:a=1[{out}]"])


def slide_frame(index: int, w: str, h: str, out: str) -> str:
    """Build a filter chain that turns the first frame of an input into one WxH slide."""
    src = f"[{index}:v:0]trim=end_frame=1,setpts=PTS-STARTPTS"

    if config.visual_magic_fill != "blur":
        return (
            f"{src},{fit(w, h, str(config.visual_magic_color))},format=yuv420p[{out}]"
        )

    # Blurred, zoomed copy fills the frame; the whole image is centered on top.
    # Only one frame is processed here, so the blur is cheap.
    return (
        f"{src},format=yuv420p,split[bg{index}][fg{index}];"
        f"[bg{index}]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},boxblur=20:2,eq=brightness=-0.12[bgb{index}];"
        f"[fg{index}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs{index}];"
        f"[bgb{index}][fgs{index}]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[{out}]"
    )


def slideshow(first: int, n: int, w: str, h: str, out: str) -> str:
    """Build a 1 fps slideshow of n image inputs starting at input index `first`.

    Each image is held for visual_magic_image_seconds; the sequence loops
    forever so the video always lasts as long as the audio (-shortest cuts it).
    """
    frames = max(1, int(config.visual_magic_image_seconds))
    chains: list[str] = []

    for i in range(n):
        chains.append(slide_frame(first + i, w, h, f"s{i}"))

    if n == 1:
        chains.append(f"[s0]loop=loop=-1:size=1,settb=1,setpts=N,fps=1[{out}]")
        return ";".join(chains)

    joined = "".join(f"[s{i}]" for i in range(n))
    chains.append(
        f"{joined}concat=n={n}:v=1:a=0,"
        f"loop=loop=-1:size={n}:start=0,"
        f"settb=1,setpts=N*{frames},fps=1[{out}]"
    )
    return ";".join(chains)


# --- Magic ---


def do_image_magic(file: FileStorage) -> bytes | None:
    with temp_dir() as d:
        src = save(file, Path(d) / "input.bin")

        return ffmpeg(
            [
                *get_input(src, IMAGE_FORMATS),
                "-frames:v",
                "1",
                "-qscale:v",
                str(config.image_magic_quality),
            ],
            Path(d) / "output.jpg",
        )


def do_audio_magic(file: FileStorage) -> bytes | None:
    with temp_dir() as d:
        src = save(file, Path(d) / "input.bin")

        return ffmpeg(
            [
                *get_input(src, AUDIO_FORMATS),
                "-c:a",
                "libmp3lame",
                "-q:a",
                str(config.audio_magic_quality),
            ],
            Path(d) / "output.mp3",
        )


def do_video_magic(file: FileStorage) -> bytes | None:
    with temp_dir() as d:
        src = save(file, Path(d) / "input.bin")

        return ffmpeg(
            [
                *get_input(src, VIDEO_FORMATS),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                str(config.video_magic_quality),
                "-c:a",
                "libmp3lame",
                "-q:a",
                str(config.video_magic_audio_quality),
                "-movflags",
                "+faststart",
            ],
            Path(d) / "output.mp4",
        )


def do_album_magic(files: list[FileStorage]) -> bytes | None:
    if not files:
        return None

    with temp_dir() as d:
        inputs: list[str] = []

        for i, file in enumerate(files):
            src = save(file, Path(d) / f"input_{i}.bin")
            inputs += get_input(src, AUDIO_FORMATS)

        return ffmpeg(
            [
                *inputs,
                "-filter_complex",
                audio_concat(len(files), "a"),
                "-map",
                "[a]",
                "-c:a",
                "libmp3lame",
                "-q:a",
                str(config.album_magic_quality),
            ],
            Path(d) / "output.mp3",
        )


def do_visual_magic(files: list[FileStorage]) -> bytes | None:
    # Images keep their upload order and become slides
    images = [f for f in files if utils.is_image_file(f)]
    audios = [f for f in files if utils.is_audio_file(f)]

    if (not images) or (not audios):
        return None

    with temp_dir() as d:
        inputs: list[str] = []

        for i, file in enumerate(audios):
            src = save(file, Path(d) / f"audio_{i}.bin")
            inputs += get_input(src, AUDIO_FORMATS)

        for i, file in enumerate(images):
            img = save(file, Path(d) / f"image_{i}.bin")
            inputs += get_input(img, IMAGE_FORMATS)

        n = len(audios)
        w = str(config.visual_magic_width)
        h = str(config.visual_magic_height)

        # Slides repeat at 1 fps until the audio ends. The output ends with the
        # real audio (-shortest), never with a duration read from a (spoofable)
        # file header; -t is a hard cap.
        video = slideshow(n, len(images), w, h, "v")

        return ffmpeg(
            [
                *inputs,
                "-filter_complex",
                f"{audio_concat(n, 'a')};{video}",
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-tune",
                "stillimage",
                "-crf",
                str(config.visual_magic_video_quality),
                "-c:a",
                "libmp3lame",
                "-q:a",
                str(config.visual_magic_audio_quality),
                "-shortest",
                "-t",
                str(config.visual_magic_max_duration),
                "-movflags",
                "+faststart",
            ],
            Path(d) / "output.mp4",
        )


def do_gif_magic(files: list[FileStorage]) -> bytes | None:
    # Same rule as is_gif_magic: existing GIFs are not used as frames
    images = [f for f in files if not utils.is_gif_file(f)]

    if len(images) < 2:
        return None

    with temp_dir() as d:
        inputs: list[str] = []

        for i, file in enumerate(images):
            src = save(file, Path(d) / f"input_{i}.bin")
            inputs += get_input(src, IMAGE_FORMATS)

        n = len(images)
        w = str(config.gif_magic_width)
        h = str(config.gif_magic_height)
        fps = str(config.gif_magic_fps)
        bg = str(config.gif_magic_color)

        # One ffmpeg run: first frame of each image -> same size ->
        # concat -> fixed frame rate -> palette for better GIF colors
        chains = [
            f"[{i}:v:0]trim=end_frame=1,setpts=PTS-STARTPTS,"
            f"{fit(w, h, bg)},format=rgb24[f{i}]"
            for i in range(n)
        ]

        joined = "".join(f"[f{i}]" for i in range(n))

        graph = ";".join(
            [
                *chains,
                f"{joined}concat=n={n}:v=1:a=0,settb=1/1000,"
                f"setpts=N/({fps}*TB),split[s0][s1]",
                "[s0]palettegen=stats_mode=full[p]",
                "[s1][p]paletteuse",
            ]
        )

        return ffmpeg(
            [*inputs, "-filter_complex", graph, "-r", fps],
            Path(d) / "output.gif",
        )
