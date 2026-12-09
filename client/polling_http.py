"""Single-owner, cancellable HTTP I/O for the two loopback transports."""
import http.client
import select
import socket
import time


class _PollingSocket(socket.socket):
    def __init__(self, original, check, deadline):
        super().__init__(family=original.family, type=original.type,
                         proto=original.proto, fileno=original.detach())
        self.check = check
        self.deadline = deadline
        self.setblocking(False)

    def _wait(self, *, write=False):
        while True:
            self.check()
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('HTTP deadline exceeded')
            readable, writable, exceptional = select.select(
                [] if write else [self], [self] if write else [], [self],
                min(.05, remaining))
            self.check()
            if exceptional:
                raise OSError('HTTP socket error')
            if readable or writable:
                return

    def recv_into(self, buffer, nbytes=0, flags=0):
        # socket.makefile() uses SocketIO.readinto -> socket.recv_into.
        while True:
            self._wait()
            try:
                return super().recv_into(buffer, nbytes, flags)
            except (BlockingIOError, InterruptedError):
                continue

    def sendall(self, data, flags=0):
        with memoryview(data).cast('B') as view:
            offset = 0
            while offset < len(view):
                self._wait(write=True)
                try:
                    sent = super().send(view[offset:], flags)
                except (BlockingIOError, InterruptedError):
                    continue
                if not sent:
                    raise OSError('HTTP socket closed during send')
                offset += sent


def connection(port, *, deadline, check, timeout):
    """Standard HTTPConnection with a per-instance loopback socket factory."""
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)

    def connect(address, timeout=None, source_address=None):
        check()
        if address != ('127.0.0.1', port) or source_address is not None:
            raise ValueError('Only the configured loopback address is allowed')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('HTTP deadline exceeded')
        sock = socket.create_connection(address, timeout=min(.25, remaining))
        try:
            check()
            return _PollingSocket(sock, check, deadline)
        finally:
            sock.close()  # harmless after detach; closes on earlier failure

    # CPython 3.10–3.12 HTTPConnection.connect calls this socket factory.
    conn._create_connection = connect
    return conn
