#!/usr/bin/env python3
"""Exercise the recovery TCP fallback using a local peer."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event
import unittest


CLIENT = Path(__file__).resolve().parents[1] / "scripts/tcp-client.py"


def receive_image(listener):
    connection, _ = listener.accept()
    with connection:
        connection.settimeout(4)
        connection.sendall(b"receiver ready\n")
        digest = sha256()
        while data := connection.recv(4096):
            digest.update(data)
        connection.sendall(digest.hexdigest().encode() + b"\n")


class RecoveryTransportTests(unittest.TestCase):
    def test_shell_can_reply_before_closing(self):
        command = b"echo done\nexit\n"

        def wait_for_command(listener):
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(4)
                self.assertEqual(connection.makefile("rb").read(len(command)), command)
                connection.settimeout(0.1)
                with self.assertRaises(TimeoutError):
                    connection.recv(1)
                connection.sendall(b"done\n")

        with socket.create_server(("127.0.0.1", 0)) as listener, ThreadPoolExecutor() as pool:
            listener.settimeout(4)
            peer = pool.submit(wait_for_command, listener)
            port = str(listener.getsockname()[1])
            result = subprocess.run([sys.executable, "-I", CLIENT, "--no-half-close", "-w2", "127.0.0.1", port],
                                    input=command, capture_output=True, timeout=5, check=True)
            peer.result()
        self.assertEqual(result.stdout, b"done\n")

    def test_payload_and_eof(self):
        payload = b"\x00\xffgts4lv\n" * 32768
        with socket.create_server(("127.0.0.1", 0)) as listener, ThreadPoolExecutor() as pool:
            listener.settimeout(4)
            peer = pool.submit(receive_image, listener)
            port = str(listener.getsockname()[1])
            result = subprocess.run([sys.executable, "-I", CLIENT, "-s", "127.0.0.1", "-w2", "127.0.0.1", port],
                                    input=payload, capture_output=True, timeout=5, check=True)
            peer.result()
        self.assertEqual(result.stdout, b"receiver ready\n" + sha256(payload).hexdigest().encode() + b"\n")

    def test_payload_after_peer_half_close(self):
        payload = b"\x00\xffgts4lv\n" * 32768

        def receive_only(listener):
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(4)
                connection.shutdown(socket.SHUT_WR)
                digest = sha256()
                while data := connection.recv(4096):
                    digest.update(data)
                return digest.digest()

        with socket.create_server(("127.0.0.1", 0)) as listener, ThreadPoolExecutor() as pool:
            listener.settimeout(4)
            peer = pool.submit(receive_only, listener)
            port = str(listener.getsockname()[1])
            result = subprocess.run([sys.executable, "-I", CLIENT, "-w2", "127.0.0.1", port],
                                    input=payload, capture_output=True, timeout=5, check=True)
            self.assertEqual(peer.result(), sha256(payload).digest())
        self.assertEqual(result.stdout, b"")

    def test_read_timeout(self):
        finish = Event()

        def wait_without_reply(listener):
            connection, _ = listener.accept()
            with connection:
                finish.wait(4)

        with socket.create_server(("127.0.0.1", 0)) as listener, ThreadPoolExecutor() as pool:
            listener.settimeout(4)
            peer = pool.submit(wait_without_reply, listener)
            port = str(listener.getsockname()[1])
            try:
                result = subprocess.run([sys.executable, "-I", CLIENT, "-w1", "127.0.0.1", port],
                                        input=b"test", capture_output=True, timeout=4)
            finally:
                finish.set()
            peer.result()
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"connection made no progress", result.stderr)


if __name__ == "__main__":
    unittest.main()
