"""Tek örnek: ikinci kez başlatılan AnarcoCAD dosyalarını çalışan pencereye (yeni sekme olarak) iletip kapanır."""
import getpass
import hashlib
import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def server_name():
    """Kullanıcı (ve HOME) başına ayrı ad: testler ve farklı kullanıcılar birbirine karışmaz."""
    try:
        user = getpass.getuser()
    except Exception:
        user = "kullanici"
    raw = f"{user}|{Path.home()}|{os.environ.get('CAD_INSTANCE', '')}"
    return "anarcocad-" + hashlib.sha1(raw.encode()).hexdigest()[:12]


def send_to_running(paths, timeout_ms=800):
    """Çalışan örnek varsa dosya yollarını ona gönderir ve True döner."""
    sock = QLocalSocket()
    sock.connectToServer(server_name())
    if not sock.waitForConnected(timeout_ms):
        return False
    sock.write((json.dumps({"open": [str(p) for p in paths]}) + "\n").encode("utf-8"))
    sock.flush()
    ok = True
    if sock.bytesToWrite() > 0:                    # her şey yazıldıysa waitForBytesWritten False döner; bu hata değil
        ok = sock.waitForBytesWritten(timeout_ms) or sock.bytesToWrite() == 0
    sock.disconnectFromServer()
    if sock.state() != QLocalSocket.UnconnectedState:
        sock.waitForDisconnected(timeout_ms)
    return ok


class InstanceServer(QObject):
    received = Signal(list)          # açılacak dosya yolları (boş liste: yalnız pencereyi öne getir)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._connected)
        name = server_name()
        QLocalServer.removeServer(name)               # önceki çökmeden kalan bayat soket
        self.ok = self.server.listen(name)

    def _connected(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            buf = bytearray()

            def read(sock=sock, buf=buf):
                buf.extend(bytes(sock.readAll()))
                while b"\n" in buf:
                    line, _, rest = bytes(buf).partition(b"\n")
                    buf[:] = rest
                    try:
                        paths = json.loads(line.decode("utf-8")).get("open", [])
                    except (ValueError, AttributeError):
                        paths = []
                    self.received.emit([str(p) for p in paths])
            sock.readyRead.connect(read)
            sock.disconnected.connect(sock.deleteLater)
            if sock.bytesAvailable():
                read()
