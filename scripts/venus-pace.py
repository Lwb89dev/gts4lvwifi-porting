"""Compare unpaced and real-time H.264 decode of the same synthetic stream."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile


FRAMES = 60
TRACE_ROOT = Path("/sys/kernel/tracing/instances")
TRACE_EVENTS = (
    "v4l2/v4l2_qbuf", "v4l2/v4l2_dqbuf", "vb2/vb2_buf_queue", "vb2/vb2_buf_done",
)


def ffmpeg(*args, loglevel="error", check=True):
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", loglevel, *args],
        text=True, capture_output=True, timeout=20, check=check,
    )


def decode(clip, decoder, paced, verbose=False):
    timing = ["-readrate", "1"] if paced else []
    return ffmpeg(*timing, "-c:v", decoder, "-i", str(clip), "-map", "0:v:0",
                  "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-f", "framemd5", "-",
                  loglevel="verbose" if verbose else "error", check=not verbose)


def hashes(output):
    return [line.rsplit(",", 1)[1].strip() for line in output.splitlines()
            if line and not line.startswith("#")]


@contextmanager
def tracing(enabled):
    if not enabled:
        yield None
        return
    if not TRACE_ROOT.is_dir():
        raise RuntimeError("V4L2 traces need the trace-enabled diagnostic kernel")
    trace = TRACE_ROOT / f"gts4lv-venus-{os.getpid()}"
    trace.mkdir()
    try:
        (trace / "tracing_on").write_text("0\n")
        for event in TRACE_EVENTS:
            (trace / "events" / event / "enable").write_text("1\n")
        yield trace
    finally:
        trace.rmdir()


def describe_run(reference, actual):
    if not actual:
        return "no decoded frames"
    mismatch = next((number for number, (a, b) in enumerate(zip(reference, actual), 1)
                     if a != b), None)
    if mismatch is not None:
        return f"first pixel mismatch at frame {mismatch}"
    if len(actual) < len(reference):
        return "all available frames match the software prefix"
    if len(actual) > len(reference):
        return "extra frames after the software reference"
    return "all pixels match the software reference"


def trial(clip, decoder, paced, reference, trace, number):
    if trace:
        (trace / "trace").write_text("\n")
        (trace / "tracing_on").write_text("1\n")
    try:
        result = decode(clip, decoder, paced, verbose=True)
    finally:
        if trace:
            (trace / "tracing_on").write_text("0\n")

    timing = "paced" if paced else "unpaced"
    actual = hashes(result.stdout)
    print(f"Pair {number}, {timing}: {len(actual)}/{len(reference)} frames, exit {result.returncode}, "
          f"{describe_run(reference, actual)}", flush=True)
    passed = result.returncode == 0 and actual == reference
    if trace or not passed:
        print(result.stderr, end="", flush=True)
    if trace:
        print((trace / "trace").read_text(), end="", flush=True)
    return passed


def check_tablet():
    model = Path("/proc/device-tree/model").read_bytes()
    cmdline = Path("/proc/cmdline").read_text().split()
    boards = {"androidboot.em.model=SM-T720", "androidboot.em.model=SM-T720N"}
    if b"GTS4LVWIFI" not in model or boards.isdisjoint(cmdline):
        raise RuntimeError("expected a gts4lvwifi tablet")


def run(args):
    if not args.software:
        check_tablet()
    decoder = "h264" if args.software else "h264_v4l2m2m"
    work_parent = None if args.software else "/run"
    with tempfile.TemporaryDirectory(dir=work_parent, prefix="gts4lv-venus-pace.") as work:
        clip = Path(work) / "test.h264"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x480:rate=30", "-frames:v", str(FRAMES),
               "-c:v", "libx264", "-profile:v", "baseline", "-preset", "ultrafast", "-f", "h264", str(clip))
        reference = hashes(decode(clip, "h264", paced=False).stdout)
        if len(reference) != FRAMES or len(set(reference)) != FRAMES:
            raise RuntimeError("invalid software reference")
        print(f"{decoder}: {args.pairs} pairs, {FRAMES} frames each at 640×480", flush=True)
        with tracing(args.trace) as trace:
            return run_pairs(clip, decoder, reference, trace, args.pairs)


def run_pairs(clip, decoder, reference, trace, count):
    failed = 0
    for pair in range(1, count + 1):
        for paced in (False, True):
            failed += not trial(clip, decoder, paced, reference, trace, pair)
    return int(failed != 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--software", action="store_true", help="exercise the harness on the host")
    mode.add_argument("--trace", action="store_true", help="include V4L2 traces from the tablet")
    parser.add_argument("--pairs", type=int, choices=range(1, 6), default=5)
    try:
        return run(parser.parse_args())
    except subprocess.CalledProcessError as error:
        sys.exit(f"Venus pace test: {error.stderr.strip() or error}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Venus pace test: {error}")


if __name__ == "__main__":
    sys.exit(main())
