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


def panel_state(path):
    with socket.socket(socket.AF_UNIX) as ipc:
        ipc.settimeout(0.25)
        ipc.connect(str(path))
        ipc.sendall(b"j/monitors all")
        with ipc.makefile("r", encoding="utf-8") as response:
            monitors = json.load(response)
    return next((item for item in monitors if item["name"] == "DSI-1"), None)


def hypr_socket():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        return None
    hypr_dir = Path(runtime) / "hypr"
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if signature:
        return hypr_dir / signature / ".socket.sock"
    if not hypr_dir.is_dir():
        return None
    for entry in sorted(hypr_dir.iterdir()):
        sock = entry / ".socket.sock"
        if sock.exists():
            return sock
    return None


def preview(camera, target):
    Gst.init(None)
    pipeline = Gst.parse_launch(
        "pipewiresrc name=camera ! queue ! video/x-raw,width=640,height=480 ! "
        "videoconvert ! glimagesink name=display sync=false"
    )
    source = pipeline.get_by_name("camera")
    display = pipeline.get_by_name("display")
    props = Gst.Structure.new_empty("properties")
    props.set_value("node.dont-fallback", True)
    props.set_value("node.dont-reconnect", True)
    source.set_property("target-object", target)
    source.set_property("stream-properties", props)

    rotation = 0
    playing = None

    def set_playing(active):
        nonlocal playing
        if active != playing:
            pipeline.set_state(Gst.State.PLAYING if active else Gst.State.NULL)
            playing = active

    def update_panel(path):
        nonlocal rotation
        try:
            panel = panel_state(path)
        except (OSError, ValueError):
            return GLib.SOURCE_CONTINUE
        if panel is None:
            return GLib.SOURCE_CONTINUE

        # The sensors are upright in native landscape and face opposite ways.
        transform = panel["transform"]
        method = (transform if camera == "rear" else -transform) % 4
        if method != rotation:
            display.set_property("rotate-method", method)
            rotation = method
        # Release the camera while the panel is off so it reopens after wake.
        set_playing(panel.get("dpmsStatus", True))
        return GLib.SOURCE_CONTINUE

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
        path = hypr_socket()
        if path is not None:
            update_panel(path)
            GLib.timeout_add(500, update_panel, path)
        if playing is None:
            set_playing(True)
        loop.run()
    finally:
        pipeline.set_state(Gst.State.NULL)
    return status


if __name__ == "__main__":
    try:
        sys.exit(preview(*sys.argv[1:]))
    except GLib.Error as error:
        sys.exit(f"gts4lv-camera: {error.message}")
