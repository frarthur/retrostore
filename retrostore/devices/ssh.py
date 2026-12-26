"""Real-device backend: transfer an IPA over SSH/SFTP and run ipainstaller.

iOS 9's OpenSSH only offers legacy algorithms (ssh-rsa host keys, SHA-1 key
exchange, CBC ciphers, hmac-sha1). Paramiko 3.5 still ships them; this module
explicitly moves them to the front of the negotiation lists before connecting.
"""

from __future__ import annotations

import logging
import posixpath
import re
import shlex
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

import paramiko

from ..errors import JobCancelledError
from ..models import DeviceStatus
from ..util import utc_now_iso
from .base import (
    DeviceAuthError,
    DeviceError,
    DeviceInstallError,
    DeviceOfflineError,
    DeviceTimeoutError,
    InstallOutcome,
)

logger = logging.getLogger("retrostore.ssh")

REMOTE_DOCUMENTS = "/var/mobile/Documents"
UPLOAD_CHUNK = 64 * 1024

LEGACY_KEX = (
    "diffie-hellman-group14-sha1",
    "diffie-hellman-group1-sha1",
    "diffie-hellman-group-exchange-sha1",
)
LEGACY_HOST_KEYS = ("ssh-rsa",)
LEGACY_CIPHERS = ("aes128-cbc", "3des-cbc", "aes128-ctr")
LEGACY_MACS = ("hmac-sha1",)

STATUS_COMMAND = (
    'echo "RS_MODEL=$(uname -m 2>/dev/null)"; '
    'echo "RS_OS=$(sw_vers -productVersion 2>/dev/null)"; '
    'echo "RS_IPA=$(command -v ipainstaller 2>/dev/null)"; '
    'echo "RS_FILZA=$(command -v filza 2>/dev/null || ([ -d /Applications/Filza.app ] && echo /Applications/Filza.app) || true)"; '
    'echo "RS_CYDIA=$(test -d /Applications/Cydia.app && echo yes || echo no)"; '
    'echo "RS_APPSYNC=$(dpkg -l 2>/dev/null | grep -qi appsync && echo yes || echo no)"; '
    'echo "RS_FREE_KB=$(df -k /var/mobile/Documents 2>/dev/null | awk \'NR==2 {print $4}\')"; '
    'echo "RS_DOCS=$(test -d /var/mobile/Documents && echo yes || echo no)"'
)


def _prioritize(current: Any, preferred: tuple[str, ...]) -> tuple[str, ...]:
    existing = tuple(current or ())
    first = [name for name in preferred if name in existing]
    return tuple(first) + tuple(name for name in existing if name not in first)


def configure_legacy_algorithms(transport: paramiko.Transport) -> paramiko.Transport:
    """Put legacy ssh-rsa / SHA-1 / CBC / hmac-sha1 algorithms first."""
    options = transport.get_security_options()
    options.kex = _prioritize(options.kex, LEGACY_KEX)
    options.key_types = _prioritize(options.key_types, LEGACY_HOST_KEYS)
    options.ciphers = _prioritize(options.ciphers, LEGACY_CIPHERS)
    options.digests = _prioritize(options.digests, LEGACY_MACS)
    # Paramiko 3.5 keeps public-key auth algorithms separately; password auth is
    # used by RetroStore, but enabling ssh-rsa here keeps key auth possible.
    pubkeys = getattr(transport, "_preferred_pubkeys", None)
    if pubkeys:
        transport._preferred_pubkeys = _prioritize(pubkeys, ("ssh-rsa",))  # type: ignore[attr-defined]
    return transport


def legacy_transport_factory(sock: Any, disabled_algorithms: Any = None) -> paramiko.Transport:
    """Transport factory passed to SSHClient.connect()."""
    transport = paramiko.Transport(sock, disabled_algorithms=disabled_algorithms)
    return configure_legacy_algorithms(transport)


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def parse_status_output(output: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in output.splitlines():
        match = re.match(r"^RS_([A-Z_]+)=(.*)$", line.strip("\r"))
        if match and match.group(1) not in values:
            values[match.group(1)] = match.group(2).strip()
    return values


def _truncate(text: str, limit: int = 300) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


class SSHDeviceBackend:
    """Paramiko-based jailbroken-device backend."""

    def __init__(
        self,
        host: str,
        port: int = 22,
        username: str = "root",
        password: str = "alpine",
        *,
        timeout: float = 8.0,
        install_timeout: float = 120.0,
        ssh_client_cls: Any = None,
    ) -> None:
        self.host = (host or "").strip()
        self.port = int(port)
        self.username = username or "root"
        self.password = password or ""
        self.timeout = float(timeout)
        self.install_timeout = float(install_timeout)
        self._ssh_client_cls = ssh_client_cls or paramiko.SSHClient

    # -- connection helpers -------------------------------------------------

    def _map_connect_error(self, exc: Exception) -> DeviceError:
        endpoint = f"{self.host}:{self.port}"
        if isinstance(exc, paramiko.AuthenticationException):
            return DeviceAuthError(
                f"Authentification SSH refusée sur {endpoint} : vérifie l'utilisateur et le mot de passe root "
                "(« alpine » par défaut sur iOS 9)."
            )
        if isinstance(exc, (socket.timeout, TimeoutError)):
            return DeviceTimeoutError(
                f"Délai SSH dépassé vers {endpoint} : l'appareil est peut-être hors ligne, verrouillé ou sur un autre réseau."
            )
        if isinstance(exc, paramiko.ssh_exception.NoValidConnectionsError):
            return DeviceOfflineError(
                f"Appareil injoignable sur {endpoint} : vérifie l'adresse IP, le Wi-Fi et qu'OpenSSH est démarré."
            )
        if isinstance(exc, paramiko.SSHException):
            message = str(exc)
            low = message.lower()
            if "banner" in low or "timed out" in low or "timeout" in low:
                return DeviceOfflineError(
                    f"L'appareil {endpoint} n'a pas répondu au handshake SSH : OpenSSH est-il installé et démarré ?"
                )
            if any(word in low for word in ("incompatible", "no acceptable", "negotiat", "kex", "cipher", "host key")):
                return DeviceError(
                    "Négociation SSH impossible avec l'appareil. Active les algorithmes legacy (ssh-rsa, "
                    f"diffie-hellman-group14-sha1, aes128-cbc, hmac-sha1) — détail : {_truncate(message)}"
                )
            return DeviceError(f"Erreur SSH vers {endpoint} : {_truncate(message)}")
        if isinstance(exc, (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError, EOFError)):
            return DeviceOfflineError(
                f"Connexion refusée ou interrompue sur {endpoint} : OpenSSH est-il démarré sur l'appareil ?"
            )
        if isinstance(exc, OSError):
            return DeviceOfflineError(f"Appareil injoignable sur {endpoint} : {_truncate(str(exc))}")
        return DeviceError(f"Connexion SSH impossible vers {endpoint} : {_truncate(str(exc))}")

    def _connect(self) -> Any:
        if not self.host:
            raise DeviceOfflineError("Adresse IP de l'appareil non configurée (panneau Appareil).")
        client = self._ssh_client_cls()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                timeout=self.timeout,
                banner_timeout=self.timeout,
                auth_timeout=self.timeout,
                channel_timeout=self.timeout,
                allow_agent=False,
                look_for_keys=False,
                transport_factory=legacy_transport_factory,
            )
        except Exception as exc:  # noqa: BLE001 - mapped to typed device errors
            try:
                client.close()
            except Exception:
                pass
            raise self._map_connect_error(exc) from exc
        return client

    def _exec(self, client: Any, command: str, timeout: float | None = None) -> tuple[int, str, str]:
        wait = self.timeout + 4.0 if timeout is None else float(timeout)
        try:
            _stdin, stdout, stderr = client.exec_command(command, timeout=wait)
            out = _as_text(stdout.read())
            err = _as_text(stderr.read())
            channel = getattr(stdout, "channel", None)
            code = int(channel.recv_exit_status()) if channel is not None else 0
            return code, out, err
        except (socket.timeout, TimeoutError) as exc:
            raise DeviceTimeoutError("La commande SSH a expiré : l'appareil ne répond plus.") from exc
        except paramiko.SSHException as exc:
            raise DeviceError(f"Erreur d'exécution SSH : {_truncate(str(exc))}") from exc
        except OSError as exc:
            raise DeviceOfflineError(f"Connexion SSH perdue : {_truncate(str(exc))}") from exc

    # -- status -------------------------------------------------------------

    def _status_from_output(self, output: str) -> DeviceStatus:
        values = parse_status_output(output)
        if "MODEL" not in values and "DOCS" not in values:
            raise DeviceError("Réponse SSH inattendue : impossible de lire l'état de l'appareil.")
        ipa_path = values.get("IPA") or None
        filza_raw = values.get("FILZA") or ""
        filza = bool(filza_raw)
        cydia = values.get("CYDIA", "").lower() == "yes"
        appsync = values.get("APPSYNC", "").lower() == "yes"
        docs = values.get("DOCS", "").lower() == "yes" or values.get("DOCS", "").lower() == "true"
        ipainstaller = bool(ipa_path)
        jailbreak = bool(cydia or filza or ipainstaller)
        free_bytes: int | None = None
        try:
            kb = int(re.sub(r"[^0-9]", "", values.get("FREE_KB", "")) or "0")
            if kb > 0:
                free_bytes = kb * 1024
        except ValueError:
            free_bytes = None
        ios_version = values.get("OS") or None
        arch = values.get("MODEL") or None
        notes: list[str] = []
        if not docs:
            notes.append("/var/mobile/Documents semble absent : le transfert peut échouer.")
        if not jailbreak:
            notes.append("Cydia, Filza et ipainstaller sont absents : vérifie le jailbreak et AppSync Unified.")
        if not appsync:
            if ipainstaller:
                notes.append("ipainstaller est présent mais AppSync Unified n'est pas détecté : l'installation peut échouer.")
            else:
                notes.append(
                    "AppSync Unified n'est pas détecté : installe-le depuis Cydia pour autoriser les installations non signées."
                )
        notes.append("Désactive le verrouillage automatique (Réglages > Général > Verrouillage auto > Jamais) pendant l'installation.")
        endpoint = f"{self.host}:{self.port}"
        if ipainstaller:
            return DeviceStatus(
                backend="ssh",
                connected=True,
                state="ready",
                label="Appareil prêt (SSH + ipainstaller)",
                message=f"SSH opérationnel sur {endpoint} : installation directe via ipainstaller.",
                arch=arch,
                ios_version=ios_version,
                jailbreak=jailbreak,
                cydia=cydia,
                filza=filza,
                ipainstaller=True,
                ipainstaller_path=ipa_path,
                appsync=appsync,
                free_bytes=free_bytes,
                docs_writable=docs,
                checked_at=utc_now_iso(),
                notes=notes,
            )
        return DeviceStatus(
            backend="ssh",
            connected=True,
            state="transferred_only",
            label="SSH connecté — transfert seul",
            message=(
                f"SSH opérationnel sur {endpoint}, mais ipainstaller est absent : l'IPA sera transféré dans "
                "/var/mobile/Documents pour une installation manuelle via Filza."
            ),
            arch=arch,
            ios_version=ios_version,
            jailbreak=jailbreak,
            cydia=cydia,
            filza=filza,
            ipainstaller=False,
            ipainstaller_path=None,
            appsync=appsync,
            free_bytes=free_bytes,
            docs_writable=docs,
            checked_at=utc_now_iso(),
            notes=notes,
        )

    def _read_status(self, client: Any) -> DeviceStatus:
        _code, out, _err = self._exec(client, STATUS_COMMAND, timeout=self.timeout + 6.0)
        return self._status_from_output(out)

    def get_status(self) -> DeviceStatus:
        client = self._connect()
        try:
            return self._read_status(client)
        finally:
            try:
                client.close()
            except Exception:
                pass

    # -- installation -------------------------------------------------------

    @staticmethod
    def _cleanup_remote(sftp: Any, remote_path: str | None) -> None:
        if not remote_path:
            return
        try:
            sftp.remove(remote_path)
            logger.info("Cleaned remote file %s", remote_path)
        except Exception:
            try:
                sftp.posix_remove(remote_path)  # type: ignore[attr-defined]
            except Exception:
                pass

    def install(
        self,
        *,
        local_path: Path,
        remote_filename: str,
        app_title: str,
        app_version: str | None,
        cancel_event: threading.Event,
        on_transfer: Callable[[int, int], None],
        on_stage: Callable[[str, str], None],
    ) -> InstallOutcome:
        safe_name = posixpath.basename(remote_filename)
        if not re.match(r"^[A-Za-z0-9._-]+\.ipa$", safe_name):
            raise DeviceError("Nom de fichier distant invalide.")
        remote_path = f"{REMOTE_DOCUMENTS}/{safe_name}"
        local_size = local_path.stat().st_size
        client = self._connect()
        sftp = None
        upload_started = False
        try:
            if cancel_event.is_set():
                raise JobCancelledError()
            status = self._read_status(client)
            if status.free_bytes is not None and local_size + 1024 * 1024 > status.free_bytes:
                raise DeviceError(
                    f"Espace insuffisant sur l'appareil : {local_size} octets à transférer, "
                    f"{status.free_bytes} octets disponibles dans /var/mobile/Documents."
                )
            _code, out, err = self._exec(client, f"mkdir -p {shlex.quote(REMOTE_DOCUMENTS)}", timeout=self.timeout)
            sftp = client.open_sftp()
            on_stage("transferring", f"Transfert de {safe_name} vers /var/mobile/Documents…")
            if cancel_event.is_set():
                raise JobCancelledError()
            upload_started = True
            sent = 0
            last_cb = 0.0
            with local_path.open("rb") as source:
                remote_file = sftp.open(remote_path, "wb")
                try:
                    if hasattr(remote_file, "set_pipelined"):
                        remote_file.set_pipelined(False)
                    while True:
                        if cancel_event.is_set():
                            raise JobCancelledError()
                        chunk = source.read(UPLOAD_CHUNK)
                        if not chunk:
                            break
                        remote_file.write(chunk)
                        sent += len(chunk)
                        now = time.monotonic()
                        if now - last_cb >= 0.1 or sent >= local_size:
                            on_transfer(sent, local_size)
                            last_cb = now
                finally:
                    try:
                        remote_file.close()
                    except Exception:
                        pass
            if sent != local_size:
                raise DeviceError(
                    f"Transfert incomplet ({sent}/{local_size} octets). Vérifie l'espace libre et la connexion Wi-Fi."
                )
            if cancel_event.is_set():
                raise JobCancelledError()

            if not status.ipainstaller or not status.ipainstaller_path:
                return InstallOutcome(
                    status="transferred",
                    message=f"Transféré — ouvrez Filza pour installer « {app_title} » ({remote_path}).",
                    remote_path=remote_path,
                    device_backend="ssh",
                    device_label=status.label,
                )

            on_stage("installing", "Installation via ipainstaller…")
            command = f"{shlex.quote(status.ipainstaller_path)} {shlex.quote(remote_path)}"
            code, out, err = self._exec(client, command, timeout=self.install_timeout)
            if cancel_event.is_set():
                raise JobCancelledError()
            output = _truncate((out or "") + " " + (err or ""), 260)
            if code != 0:
                raise DeviceInstallError(
                    f"ipainstaller a échoué (code {code}){(' : ' + output) if output else ''}. "
                    f"L'IPA reste disponible dans {remote_path} : ouvre Filza pour réessayer."
                )
            self._cleanup_remote(sftp, remote_path)
            upload_started = False
            return InstallOutcome(
                status="installed",
                message=f"« {app_title} » installé sur l'appareil via ipainstaller."
                + (f" ({output})" if output else ""),
                remote_path=remote_path,
                device_backend="ssh",
                device_label=status.label,
            )
        except JobCancelledError:
            if upload_started:
                self._cleanup_remote(sftp, remote_path)
            raise
        except DeviceError:
            raise
        except (socket.timeout, TimeoutError) as exc:
            raise DeviceTimeoutError(
                "Délai dépassé pendant le transfert ou l'installation : l'appareil a peut-être verrouillé l'écran."
            ) from exc
        except paramiko.SSHException as exc:
            raise DeviceError(f"Erreur SFTP/SSH pendant l'installation : {_truncate(str(exc))}") from exc
        except OSError as exc:
            raise DeviceError(f"Erreur d'accès au fichier pendant l'installation : {_truncate(str(exc))}") from exc
        finally:
            try:
                if sftp is not None:
                    sftp.close()
            except Exception:
                pass
            try:
                client.close()
            except Exception:
                pass
