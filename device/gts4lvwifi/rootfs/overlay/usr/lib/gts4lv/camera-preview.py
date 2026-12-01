"""Show a PipeWire camera and keep its preview upright on the tablet."""

import json
import os
from pathlib import Path
import signal
import socket
import sys

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402


def panel_transform(path):
    with socket.socket(socket.AF_UNIX) as ipc:
        ipc.settimeout(0.25)
        ipc.connect(str(path))
        ipc.sendall(b"j/monitors")
        with ipc.makefile("r", encoding="utf-8") as response:
            monitors = json.load(response)
    return next((item["transform"] for item in monitors if item["name"] == "DSI-1"), None)


def preview(camera, target):
    Gst.init(None)
    pipeline = Gst.parse_launch(
        "pipewiresrc name=camera ! queue ! video/x-raw,width=640,height=480 ! "
        "videoconvert ! waylandsink name=display sync=false"
    )
    source = pipeline.get_by_name("camera")
    display = pipeline.get_by_name("display")
    props = Gst.Structure.new_empty("properties")
    props.set_value("node.dont-fallback", True)
    props.set_value("node.dont-reconnect", True)
    source.set_property("target-object", target)
    source.set_property("stream-properties", props)

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    rotation = 0

    def update_rotation(path):
        nonlocal rotation
        try:
            transform = panel_transform(path)
        except (OSError, ValueError):
            return GLib.SOURCE_CONTINUE
        if transform is None:
            return GLib.SOURCE_CONTINUE

        # The sensors are upright in native landscape. They face opposite ways.
        method = (transform if camera == "front" else -transform) % 4
        if method != rotation:
            display.set_property("rotate-method", method)
            rotation = method
        return GLib.SOURCE_CONTINUE

    if runtime and signature:
        path = Path(runtime) / "hypr" / signature / ".socket.sock"
        update_rotation(path)
        GLib.timeout_add(500, update_rotation, path)

    loop = GLib.MainLoop()
    status = 0

    def stop(*_):
        loop.quit()
        return GLib.SOURCE_REMOVE

    def on_error(_bus, message):
        nonlocal status
        error, _ = message.parse_error()
        print(f"gts4lv-camera: {error.message}", file=sys.stderr)
        status = 1
        stop()

    bus = pipeline.get_bus()
    bus.add_signal_watch()
    bus.connect("message::error", on_error)
    bus.connect("message::eos", stop)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, stop)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
    try:
        pipeline.set_state(Gst.State.PLAYING)
        loop.run()
    finally:
        pipeline.set_state(Gst.State.NULL)
    return status


if __name__ == "__main__":
    try:
        sys.exit(preview(*sys.argv[1:]))
    except GLib.Error as error:
        sys.exit(f"gts4lv-camera: {error.message}")
