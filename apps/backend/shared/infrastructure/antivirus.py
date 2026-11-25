"""Antivírus (ClamAV via clamd, protocolo INSTREAM) atrás de uma porta."""

import socket
import struct
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class ScannerUnavailableError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ScanResult:
    clean: bool
    signature: str = ""


class Scanner(Protocol):
    def scan(self, data: bytes) -> ScanResult: ...


class ClamdScanner:
    CHUNK = 64 * 1024

    def scan(self, data: bytes) -> ScanResult:
        try:
            with socket.create_connection(
                (settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=30
            ) as sock:
                sock.sendall(b"zINSTREAM\0")
                for i in range(0, len(data), self.CHUNK):
                    chunk = data[i : i + self.CHUNK]
                    sock.sendall(struct.pack("!L", len(chunk)) + chunk)
                sock.sendall(struct.pack("!L", 0))
                reply = b""
                while not reply.endswith(b"\0"):
                    part = sock.recv(4096)
                    if not part:
                        break
                    reply += part
        except OSError as exc:
            raise ScannerUnavailableError("Antivírus indisponível.") from exc
        text = reply.rstrip(b"\0").decode("utf-8", "replace")
        if text.endswith("OK"):
            return ScanResult(clean=True)
        if text.endswith("FOUND"):
            return ScanResult(
                clean=False, signature=text.split(":", 1)[-1].replace("FOUND", "").strip()
            )
        raise ScannerUnavailableError(f"Resposta inesperada do antivírus: {text[:100]}")


class FakeScanner:
    """Para testes: acusa o arquivo de teste EICAR e aceita o resto."""

    available = True

    def scan(self, data: bytes) -> ScanResult:
        if not self.available:
            raise ScannerUnavailableError("Antivírus indisponível (teste).")
        if EICAR in data:
            return ScanResult(clean=False, signature="Eicar-Test-Signature")
        return ScanResult(clean=True)


@lru_cache(maxsize=1)
def _scanner(path: str) -> Scanner:
    scanner: Scanner = import_string(path)()
    return scanner


def get_scanner() -> Scanner:
    return _scanner(settings.DOCUMENT_SCANNER)
