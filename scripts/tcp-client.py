"""TCP client for the tablet's recovery shell and file receivers."""

import argparse
import os
import select
import socket
import sys


CHUNK_SIZE = 64 * 1024


def exchange(conn, timeout, half_close):
    pending = b""
    input_done = False
    peer_eof = False
    while not (input_done and peer_eof):
        readable = [] if peer_eof else [conn]
        if not input_done and not pending:
            readable.append(0)
        ready, writable, _ = select.select(readable, [conn] if pending else [], [], timeout)
        if not ready and not writable:
            raise TimeoutError("connection made no progress")
        if 0 in ready:
            pending = os.read(0, CHUNK_SIZE)
            if not pending:
                if half_close:
                    conn.shutdown(socket.SHUT_WR)
                input_done = True
        if conn in writable:
            pending = pending[conn.send(pending):]
        if conn not in ready:
            continue
        data = conn.recv(CHUNK_SIZE)
        if not data:
            # A receive-only recovery listener can half-close before it has the image.
            peer_eof = True
            continue
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-s", dest="source")
    parser.add_argument("-w", type=int, default=30, dest="timeout")
    parser.add_argument("-z", action="store_true", dest="probe")
    parser.add_argument("--no-half-close", action="store_true",
                        help="wait for a recovery shell to exit after sending commands")
    parser.add_argument("host")
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.timeout <= 0:
        parser.error("port must be 1–65535 and timeout must be positive")
    source = (args.source, 0) if args.source else None
    try:
        with socket.create_connection((args.host, args.port), args.timeout, source) as conn:
            if not args.probe:
                conn.setblocking(False)
                exchange(conn, args.timeout, not args.no_half_close)
    except OSError as error:
        sys.exit(f"recovery TCP client: {error}")


if __name__ == "__main__":
    main()
