"""Exercise seeking and dynamic resolution changes on the tablet."""

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import GLib, Gst, GstApp  # noqa: E402

FPS = 30
FRAMES = 180
GOP = 30
WAIT = 5 * Gst.SECOND


def ffmpeg(*args):
    return subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", *args], text=True)


def build_video(clip, codec, width, height, count, gop, *filters):
    encoder = ["-c:v", "libx264", "-sc_threshold", "0"]
    if codec == "h265":
        encoder = ["-c:v", "libx265", "-x265-params", "scenecut=0:open-gop=0:log-level=error"]
    ffmpeg("-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={FPS}", *filters,
           "-frames:v", str(count), "-pix_fmt", "yuv420p", "-preset", "ultrafast",
           "-g", str(gop), "-bf", "2", *encoder, str(clip))


def reference_hashes(clip, count):
    manifest = ffmpeg("-i", str(clip), "-map", "0:v:0", "-fps_mode", "passthrough",
                      "-pix_fmt", "yuv420p", "-f", "framemd5", "-")
    hashes = [
        line.rsplit(",", 1)[1].strip()
        for line in manifest.splitlines() if not line.startswith("#")
    ]
    if len(hashes) != count or len(set(hashes)) != count:
        raise RuntimeError(f"Unexpected reference with {len(hashes)} frames and {len(set(hashes))} distinct hashes")
    return hashes


def buffer_hash(buffer):
    return hashlib.md5(buffer.extract_dup(0, buffer.get_size()), usedforsecurity=False).hexdigest()


def check_error(bus):
    message = bus.pop_filtered(Gst.MessageType.ERROR)
    if message:
        error, debug = message.parse_error()
        raise RuntimeError(f"{error.message} ({debug})")


def pull_sample(sink, bus):
    sample = sink.try_pull_sample(WAIT)
    check_error(bus)
    return sample


class Probe:
    def __init__(self, path, codec, hashes):
        self.hashes = hashes
        self.pipeline = Gst.parse_launch(
            f"filesrc name=source ! qtdemux ! {codec}parse ! "
            f"v4l2{codec}dec ! videoconvert ! video/x-raw,format=I420 ! "
            "appsink name=frames sync=true max-buffers=2"
        )
        self.pipeline.get_by_name("source").set_property("location", str(path))
        self.sink: GstApp.AppSink = self.pipeline.get_by_name("frames")
        self.bus = self.pipeline.get_bus()

    def read(self, start, count):
        for frame in range(start, start + count):
            sample = pull_sample(self.sink, self.bus)
            if sample is None:
                raise RuntimeError(f"Missing frame {frame}; EOS={self.sink.is_eos()}")
            buffer = sample.get_buffer()
            stream_time = sample.get_segment().to_stream_time(Gst.Format.TIME, buffer.pts)
            actual = round(stream_time * FPS / Gst.SECOND)
            if actual != frame:
                raise RuntimeError(f"Expected frame {frame}, got PTS {stream_time} ({actual})")
            digest = buffer_hash(buffer)
            if digest != self.hashes[frame]:
                raise RuntimeError(f"Pixel hash mismatch at frame {frame} ({digest})")

    def seek(self, frame, flags):
        check_error(self.bus)
        position = Gst.util_uint64_scale(frame, Gst.SECOND, FPS)
        if not self.pipeline.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | flags, position):
            check_error(self.bus)
            raise RuntimeError(f"Seek to {frame} was rejected")

    def eos(self):
        if pull_sample(self.sink, self.bus) is not None or not self.sink.is_eos():
            raise RuntimeError("Expected EOS after the last frame")


def run(clip, codec, hashes):
    probe = Probe(clip, codec, hashes)
    probe.pipeline.set_state(Gst.State.PLAYING)
    accurate = Gst.SeekFlags.ACCURATE
    try:
        probe.read(0, 3)
        print("Initial playback: frames 0–2", flush=True)
        for frame in (121, 22, 94):
            probe.seek(frame, accurate)
            probe.read(frame, 8)
            print(f"Accurate seek to {frame}: all 8 frames match", flush=True)
        probe.seek(172, accurate)
        probe.read(172, FRAMES - 172)
        probe.eos()
        print("Accurate seek to 172: all 8 final frames match and EOS reached", flush=True)
        probe.seek(34, accurate)
        probe.read(34, 8)
        print("Accurate seek after EOS to 34: all 8 frames match", flush=True)
        probe.seek(103, Gst.SeekFlags.KEY_UNIT | Gst.SeekFlags.SNAP_BEFORE)
        probe.read(90, 8)
        print("Keyframe seek to 103: resumed at frame 90, all 8 frames match", flush=True)
    finally:
        probe.pipeline.set_state(Gst.State.NULL)


def resize(work, codec):
    extension = "h264" if codec == "h264" else "hevc"
    joined = work / f"resize.{extension}"
    segment_frames = 48
    dimensions = ((640, 480), (1920, 1080), (640, 480))
    expected = []
    with joined.open("wb") as stream:
        for index, (width, height) in enumerate(dimensions):
            part = work / f"part{index}.{extension}"
            build_video(part, codec, width, height, segment_frames, 24, "-vf", f"hue=h={37 * index}")
            expected.extend((width, height, md5) for md5 in reference_hashes(part, segment_frames))
            stream.write(part.read_bytes())

    pipeline = Gst.parse_launch(
        f"filesrc name=source ! {codec}parse ! video/x-{codec},stream-format=byte-stream,alignment=au ! "
        f"v4l2{codec}dec ! videoconvert ! video/x-raw,format=I420 ! "
        "appsink name=frames sync=false max-buffers=4"
    )
    pipeline.get_by_name("source").set_property("location", str(joined))
    sink: GstApp.AppSink = pipeline.get_by_name("frames")
    bus = pipeline.get_bus()
    pipeline.set_state(Gst.State.PLAYING)
    try:
        for index, reference in enumerate(expected):
            sample = pull_sample(sink, bus)
            if sample is None:
                raise RuntimeError(f"Missing frame {index}; EOS={sink.is_eos()}")
            caps = sample.get_caps().get_structure(0)
            buffer = sample.get_buffer()
            digest = buffer_hash(buffer)
            actual = caps.get_value("width"), caps.get_value("height"), digest
            if actual != reference:
                raise RuntimeError(f"Frame {index}: expected {reference}, got {actual}")
            if index % segment_frames == segment_frames - 1:
                print(f"{actual[0]}×{actual[1]}: all {segment_frames} frames match", flush=True)
        if pull_sample(sink, bus) is not None or not sink.is_eos():
            raise RuntimeError("Expected EOS after the last frame")
        print(f"{codec}: EOS after all {len(expected)} frames", flush=True)
    finally:
        pipeline.set_state(Gst.State.NULL)


def main(mode, codec):
    model = Path("/proc/device-tree/model").read_bytes()
    cmdline = Path("/proc/cmdline").read_text().split()
    if b"GTS4LVWIFI" not in model or "androidboot.em.model=SM-T720" not in cmdline:
        raise RuntimeError("Expected a gts4lvwifi tablet")

    Gst.init(None)
    if not Gst.ElementFactory.find(f"v4l2{codec}dec"):
        raise RuntimeError(f"GStreamer element unavailable: v4l2{codec}dec")
    with tempfile.TemporaryDirectory(dir="/run", prefix="gts4lv-venus-decode.") as directory:
        work = Path(directory)
        if mode == "resize":
            resize(work, codec)
            return
        clip = work / "seek.mp4"
        print(f"{codec}: 1280×720 at {FPS} fps, {FRAMES} frames, {GOP}-frame GOP", flush=True)
        build_video(clip, codec, 1280, 720, FRAMES, GOP)
        run(clip, codec, reference_hashes(clip, FRAMES))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in {"seek", "resize"} or sys.argv[2] not in {"h264", "h265"}:
        sys.exit("Usage: python3 venus-decode.py {seek|resize} {h264|h265}")
    try:
        main(*sys.argv[1:])
    except (GLib.Error, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Venus {sys.argv[1]}: {error}")
