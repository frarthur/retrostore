"""Device backends: mock device, Paramiko legacy SSH backend, DeviceManager."""

from __future__ import annotations

import socket
import threading
from pathlib import Path

import paramiko
import pytest

from retrostore.devices.base import (
    DeviceAuthError,
    DeviceConfig,
    DeviceError,
    DeviceInstallError,
    DeviceOfflineError,
    DeviceTimeoutError,
)
from retrostore.devices.manager import DeviceManager
from retrostore.devices.mock import MockDeviceBackend
from retrostore.devices.ssh import (
    LEGACY_CIPHERS,
    LEGACY_KEX,
    LEGACY_MACS,
    STATUS_COMMAND,
    SSHDeviceBackend,
    configure_legacy_algorithms,
    legacy_transport_factory,
    parse_status_output,
)
from retrostore.errors import JobCancelledError
from retrostore.models import DeviceConfigUpdate, DeviceStatus
from tests.helpers import FakeSSHClient, StubSSHBackend, make_ssh_backend


def _callbacks():
    transfers: list[tuple[int, int]] = []
    stages: list[tuple[str, str]] = []

    def on_transfer(sent: int, total: int) -> None:
        transfers.append((sent, total))

    def on_stage(stage: str, message: str) -> None:
        stages.append((stage, message))

    return transfers, stages, on_transfer, on_stage


# ---------------------------------------------------------------------------
# Mock device


def test_mock_device_success_status_and_install(tmp_path: Path):
    backend = MockDeviceBackend(mode="success", delay_ms=0)
    status = backend.get_status()
    assert status.backend == "mock"
    assert status.state == "ready"
    assert status.connected is True
    assert status.arch == "armv7" and status.ios_version == "9.3.5"
    assert status.ipainstaller is True and status.appsync is True and status.free_bytes > 0

    ipa = tmp_path / "demo.ipa"
    ipa.write_bytes(b"x" * 10_000)
    transfers, stages, on_transfer, on_stage = _callbacks()
    event = threading.Event()
    outcome = backend.install(
        local_path=ipa,
        remote_filename="retrostore-demo-1.0-abcdef12.ipa",
        app_title="Demo",
        app_version="1.0",
        cancel_event=event,
        on_transfer=on_transfer,
        on_stage=on_stage,
    )
    assert outcome.status == "installed"
    assert outcome.device_backend == "mock"
    assert outcome.remote_path == "/var/mobile/Documents/retrostore-demo-1.0-abcdef12.ipa"
    assert "installé" in outcome.message.lower()
    assert backend.installed == ["retrostore-demo-1.0-abcdef12.ipa"]
    assert [t[0] for t in transfers] == sorted(t[0] for t in transfers)
    assert transfers[-1] == (10_000, 10_000)
    assert [s[0] for s in stages] == ["transferring", "installing"]


def test_mock_device_transfer_mode(tmp_path: Path):
    backend = MockDeviceBackend(mode="transfer", delay_ms=0)
    status = backend.get_status()
    assert status.state == "transferred_only"
    assert status.ipainstaller is False
    assert status.filza is True
    ipa = tmp_path / "demo.ipa"
    ipa.write_bytes(b"abc")
    transfers, stages, on_transfer, on_stage = _callbacks()
    outcome = backend.install(
        local_path=ipa,
        remote_filename="retrostore-demo-1.0-abcdef12.ipa",
        app_title="Demo",
        app_version="1.0",
        cancel_event=threading.Event(),
        on_transfer=on_transfer,
        on_stage=on_stage,
    )
    assert outcome.status == "transferred"
    assert "Transféré" in outcome.message
    assert "Filza" in outcome.message
    assert backend.transferred == ["retrostore-demo-1.0-abcdef12.ipa"]
    assert backend.installed == []


def test_mock_device_offline_and_auth_modes(tmp_path: Path):
    ipa = tmp_path / "demo.ipa"
    ipa.write_bytes(b"abc")
    for mode, error_type, code in (
        ("offline", DeviceOfflineError, "device_offline"),
        ("auth", DeviceAuthError, "device_auth_failed"),
    ):
        backend = MockDeviceBackend(mode=mode, delay_ms=0)
        with pytest.raises(error_type) as excinfo:
            backend.get_status()
        assert excinfo.value.code == code
        with pytest.raises(error_type):
            backend.install(
                local_path=ipa,
                remote_filename="x.ipa",
                app_title="X",
                app_version=None,
                cancel_event=threading.Event(),
                on_transfer=lambda s, t: None,
                on_stage=lambda s, m: None,
            )


def test_mock_device_cancellation(tmp_path: Path):
    backend = MockDeviceBackend(mode="success", delay_ms=0)
    event = threading.Event()
    event.set()
    with pytest.raises(JobCancelledError):
        backend.install(
            local_path=tmp_path / "x.ipa",
            remote_filename="x.ipa",
            app_title="X",
            app_version=None,
            cancel_event=event,
            on_transfer=lambda s, t: None,
            on_stage=lambda s, m: None,
        )
    assert backend.installed == []


# ---------------------------------------------------------------------------
# DeviceManager


def test_device_manager_keeps_password_private_and_caches_probe(make_settings):
    settings = make_settings(device_backend="mock", mock_mode="success", mock_delay_ms=0)
    stub_backends: list[StubSSHBackend] = []

    def ssh_factory(config: DeviceConfig) -> StubSSHBackend:
        stub = StubSSHBackend(config)
        stub_backends.append(stub)
        return stub

    manager = DeviceManager(settings, ssh_backend_factory=ssh_factory)
    public = manager.public_config()
    assert public.backend == "mock"
    assert public.has_password is True
    dumped = public.model_dump()
    assert "password" not in dumped
    assert "alpine" not in str(dumped)

    # Mock status and install work without real network.
    status = manager.probe()
    assert status.backend == "mock" and status.state == "ready"
    ipa = settings.data_dir / "x.ipa"
    ipa.write_bytes(b"abc")
    outcome = manager.install(
        ipa_path=ipa,
        remote_filename="retrostore-x.ipa",
        app_title="X",
        app_version=None,
        cancel_event=threading.Event(),
        on_transfer=lambda s, t: None,
        on_stage=lambda s, m: None,
    )
    assert outcome.status == "installed"

    # Switch to SSH with an injected backend and a new password.
    manager.update_config(DeviceConfigUpdate(backend="ssh", host=" 192.168.1.50 ", port=2222, username="root", password="s3cret"))
    config = manager.public_config()
    assert config.backend == "ssh" and config.host == "192.168.1.50" and config.port == 2222
    assert manager.config.password == "s3cret"
    assert "s3cret" not in str(public.model_dump())

    first = manager.probe()
    second = manager.probe()  # cached for a few seconds
    assert first.backend == "ssh" and first.state == "ready"
    assert len(stub_backends) == 1
    assert stub_backends[0].probe_calls == 1
    forced = manager.probe(force=True)
    assert forced.state == "ready"
    assert len(stub_backends) == 2

    # Password omitted/empty keeps the previous one; host is stripped.
    manager.update_config(DeviceConfigUpdate(backend="ssh", host="192.168.1.51", port=22, username="root", password=""))
    assert manager.config.host == "192.168.1.51"
    assert manager.config.password == "s3cret"

    # test() does not persist the submitted values.
    result = manager.test(DeviceConfigUpdate(backend="mock", host="10.0.0.1", port=22, username="root"))
    assert result.backend == "mock" and result.state == "ready"
    assert manager.public_config().backend == "ssh"
    assert manager.public_config().host == "192.168.1.51"


def test_device_manager_reports_probe_errors_as_status(make_settings):
    settings = make_settings()

    def failing_factory(config: DeviceConfig) -> StubSSHBackend:
        return StubSSHBackend(config, error=DeviceOfflineError("Appareil injoignable sur 192.168.1.99:22."))

    manager = DeviceManager(settings, ssh_backend_factory=failing_factory)
    status = manager.test(DeviceConfigUpdate(backend="ssh", host="192.168.1.99", port=22, username="root"))
    assert status.connected is False
    assert status.state == "offline"
    assert status.backend == "ssh"
    assert status.error_code == "device_offline"
    assert status.label == "Appareil hors ligne"
    assert "injoignable" in status.message

    # Unexpected exceptions are contained too.
    def crash_factory(config: DeviceConfig):
        raise RuntimeError("boom")

    manager2 = DeviceManager(settings, ssh_backend_factory=crash_factory)
    status2 = manager2.test(DeviceConfigUpdate(backend="ssh", host="192.168.1.99", port=22, username="root"))
    assert status2.state == "error"
    assert status2.error_code == "device_error"
    assert "RuntimeError" in status2.message


# ---------------------------------------------------------------------------
# SSH legacy algorithms


def test_configure_legacy_algorithms_on_real_transport():
    left, right = socket.socketpair()
    try:
        transport = paramiko.Transport(left)
        try:
            configure_legacy_algorithms(transport)
            options = transport.get_security_options()
            assert options.kex[: len(LEGACY_KEX)] == LEGACY_KEX
            assert options.key_types[0] == "ssh-rsa"
            assert options.ciphers[: len(LEGACY_CIPHERS)] == LEGACY_CIPHERS
            assert options.digests[0] == "hmac-sha1"
            assert "diffie-hellman-group14-sha1" in options.kex
            assert "diffie-hellman-group1-sha1" in options.kex
            assert "aes128-cbc" in options.ciphers and "3des-cbc" in options.ciphers
            assert "hmac-sha1" in options.digests
            assert "ssh-rsa" in options.key_types
            assert transport._preferred_pubkeys[0] == "ssh-rsa"  # noqa: SLF001
            # Modern algorithms remain available after the legacy ones.
            assert "aes128-ctr" in options.ciphers
            assert "rsa-sha2-256" in options.key_types
        finally:
            transport.close()
    finally:
        left.close()
        right.close()


def test_legacy_transport_factory_returns_configured_transport():
    left, right = socket.socketpair()
    try:
        transport = legacy_transport_factory(left)
        try:
            assert isinstance(transport, paramiko.Transport)
            assert transport.get_security_options().key_types[0] == "ssh-rsa"
            assert transport.get_security_options().digests[0] == "hmac-sha1"
        finally:
            transport.close()
    finally:
        left.close()
        right.close()


# ---------------------------------------------------------------------------
# SSH backend status


def test_ssh_status_ready_and_connect_options():
    fake = FakeSSHClient()
    backend = make_ssh_backend(fake)
    status = backend.get_status()
    assert status.backend == "ssh"
    assert status.connected is True
    assert status.state == "ready"
    assert status.label == "Appareil prêt (SSH + ipainstaller)"
    assert status.arch == "armv7"
    assert status.ios_version == "9.3.5"
    assert status.jailbreak is True and status.cydia is True and status.filza is True
    assert status.ipainstaller is True and status.ipainstaller_path == "/usr/bin/ipainstaller"
    assert status.appsync is True
    assert status.free_bytes == 1048576 * 1024
    assert status.docs_writable is True
    assert "verrouillage automatique" in " ".join(status.notes).lower()

    kwargs = fake.connect_kwargs
    assert kwargs["hostname"] == "192.168.1.50"
    assert kwargs["port"] == 22
    assert kwargs["username"] == "root"
    assert kwargs["password"] == "alpine"
    assert kwargs["timeout"] == 2.0
    assert kwargs["banner_timeout"] == 2.0
    assert kwargs["auth_timeout"] == 2.0
    assert kwargs["channel_timeout"] == 2.0
    assert kwargs["allow_agent"] is False
    assert kwargs["look_for_keys"] is False
    assert kwargs["transport_factory"] is legacy_transport_factory
    assert fake.closed is True


def test_ssh_status_transfer_only_without_ipainstaller():
    fake = FakeSSHClient({"IPA": "", "APPSYNC": "no"})
    status = make_ssh_backend(fake).get_status()
    assert status.connected is True
    assert status.state == "transferred_only"
    assert status.ipainstaller is False and status.ipainstaller_path is None
    assert status.filza is True
    assert status.appsync is False
    assert "ipainstaller est absent" in status.message
    assert any("AppSync" in note for note in status.notes)


def test_ssh_status_not_jailbroken_notes():
    fake = FakeSSHClient({"IPA": "", "FILZA": "", "CYDIA": "no", "APPSYNC": "no"})
    status = make_ssh_backend(fake).get_status()
    assert status.jailbreak is False
    assert status.state == "transferred_only"
    assert any("jailbreak" in note.lower() for note in status.notes)


def test_parse_status_output_basic():
    parsed = parse_status_output("RS_MODEL=armv7\r\nRS_IPA=/usr/bin/ipainstaller\nRS_DOCS=yes\ngarbage\n")
    assert parsed == {"MODEL": "armv7", "IPA": "/usr/bin/ipainstaller", "DOCS": "yes"}


def test_ssh_connect_error_mapping():
    backend = SSHDeviceBackend("192.168.1.50", timeout=1.0, install_timeout=1.0)
    auth = backend._map_connect_error(paramiko.AuthenticationException("Authentication failed."))  # noqa: SLF001
    assert isinstance(auth, DeviceAuthError) and auth.code == "device_auth_failed"
    assert "alpine" in auth.message

    offline = backend._map_connect_error(  # noqa: SLF001
        paramiko.ssh_exception.NoValidConnectionsError({("192.168.1.50", 22): ConnectionRefusedError()})
    )
    assert isinstance(offline, DeviceOfflineError) and offline.code == "device_offline"
    assert "192.168.1.50:22" in offline.message

    timeout = backend._map_connect_error(socket.timeout("timed out"))  # noqa: SLF001
    assert isinstance(timeout, DeviceTimeoutError) and timeout.code == "device_timeout"

    banner = backend._map_connect_error(paramiko.SSHException("Error reading SSH protocol banner"))  # noqa: SLF001
    assert isinstance(banner, DeviceOfflineError)
    assert "handshake SSH" in banner.message

    negotiation = backend._map_connect_error(paramiko.SSHException("Incompatible ssh peer (no acceptable kex algorithm)"))  # noqa: SLF001
    assert type(negotiation) is DeviceError
    assert "Négociation SSH impossible" in negotiation.message

    eof = backend._map_connect_error(EOFError())  # noqa: SLF001
    assert isinstance(eof, DeviceOfflineError)

    generic = backend._map_connect_error(RuntimeError("weird"))  # noqa: SLF001
    assert type(generic) is DeviceError and "weird" in generic.message


def test_ssh_get_status_raises_typed_connect_error():
    fake = FakeSSHClient()
    fake.connect_error = paramiko.AuthenticationException("Authentication failed.")
    backend = make_ssh_backend(fake)
    with pytest.raises(DeviceAuthError):
        backend.get_status()
    assert fake.closed is True


def test_ssh_empty_host_fails_before_connecting():
    fake = FakeSSHClient()
    backend = make_ssh_backend(fake, host="")
    with pytest.raises(DeviceOfflineError) as excinfo:
        backend.get_status()
    assert excinfo.value.code == "device_offline"
    assert fake.connect_kwargs is None


def test_ssh_command_timeout_is_mapped():
    class TimeoutStream:
        channel = None

        def read(self):
            raise socket.timeout("timed out")

    class TimeoutClient(FakeSSHClient):
        def exec_command(self, command, timeout=None):
            return TimeoutStream(), TimeoutStream(), TimeoutStream()

    backend = make_ssh_backend(TimeoutClient())
    with pytest.raises(DeviceTimeoutError):
        backend.get_status()


# ---------------------------------------------------------------------------
# SSH backend installation


def test_ssh_install_success_uploads_installs_and_cleans_up(tmp_path: Path):
    data = b"SYNTHETIC-IPA-" * 6000
    local = tmp_path / "local.ipa"
    local.write_bytes(data)
    fake = FakeSSHClient()
    backend = make_ssh_backend(fake)
    transfers, stages, on_transfer, on_stage = _callbacks()
    remote_name = "retrostore-demo-app-1-0-abcdef12.ipa"
    outcome = backend.install(
        local_path=local,
        remote_filename=remote_name,
        app_title="Demo App",
        app_version="1.0",
        cancel_event=threading.Event(),
        on_transfer=on_transfer,
        on_stage=on_stage,
    )
    remote_path = f"/var/mobile/Documents/{remote_name}"
    assert outcome.status == "installed"
    assert outcome.remote_path == remote_path
    assert outcome.device_backend == "ssh"
    assert "installé" in outcome.message
    assert "Demo App" in outcome.message
    assert outcome.device_label == "Appareil prêt (SSH + ipainstaller)"

    assert fake.sftp is not None
    assert remote_path in fake.sftp.removed
    assert remote_path not in fake.sftp.files  # deleted after success
    assert sftp_closed(fake)
    assert fake.closed is True

    commands = [command for command, _timeout in fake.commands]
    assert commands[0] == STATUS_COMMAND
    assert any(command.startswith("mkdir -p /var/mobile/Documents") for command in commands)
    install_commands = [c for c in commands if c.startswith("/usr/bin/ipainstaller ")]
    assert install_commands == [f"/usr/bin/ipainstaller {remote_path}"]
    install_timeout = [t for c, t in fake.commands if c.startswith("/usr/bin/ipainstaller ")][0]
    assert install_timeout == 5.0

    assert transfers[-1] == (len(data), len(data))
    assert transfers[0][1] == len(data)
    assert [stage for stage, _msg in stages] == ["transferring", "installing"]
    assert fake.closed is True


def sftp_closed(fake: FakeSSHClient) -> bool:
    return bool(fake.sftp is not None and fake.sftp.closed)


def test_ssh_install_falls_back_to_transfer_when_ipainstaller_missing(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"tiny-ipa-bytes")
    fake = FakeSSHClient({"IPA": ""})
    backend = make_ssh_backend(fake)
    transfers, stages, on_transfer, on_stage = _callbacks()
    remote_name = "retrostore-demo-app-1-0-abcdef12.ipa"
    outcome = backend.install(
        local_path=local,
        remote_filename=remote_name,
        app_title="Demo App",
        app_version="1.0",
        cancel_event=threading.Event(),
        on_transfer=on_transfer,
        on_stage=on_stage,
    )
    remote_path = f"/var/mobile/Documents/{remote_name}"
    assert outcome.status == "transferred"
    assert remote_path in (outcome.message or "")
    assert "Filza" in outcome.message
    assert outcome.remote_path == remote_path
    assert fake.sftp is not None
    assert bytes(fake.sftp.files[remote_path]) == b"tiny-ipa-bytes"
    assert remote_path not in fake.sftp.removed  # kept for manual install
    assert not any(c.startswith("/usr/bin/ipainstaller ") for c, _ in fake.commands)
    assert [stage for stage, _ in stages] == ["transferring"]


def test_ssh_install_failure_keeps_remote_file_for_filza(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"payload")
    fake = FakeSSHClient()
    fake.install_code = 1
    fake.install_stdout = b""
    fake.install_stderr = b"signature verification failed"
    backend = make_ssh_backend(fake)
    _t, _s, on_transfer, on_stage = _callbacks()
    remote_name = "retrostore-demo-app-1-0-abcdef12.ipa"
    with pytest.raises(DeviceInstallError) as excinfo:
        backend.install(
            local_path=local,
            remote_filename=remote_name,
            app_title="Demo App",
            app_version="1.0",
            cancel_event=threading.Event(),
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
    message = excinfo.value.message
    assert "code 1" in message
    assert "signature verification failed" in message
    assert "Filza" in message
    remote_path = f"/var/mobile/Documents/{remote_name}"
    assert remote_path in message
    assert fake.sftp is not None
    assert remote_path in fake.sftp.files  # kept for manual recovery
    assert remote_path not in fake.sftp.removed
    assert fake.closed is True


def test_ssh_install_cancelled_during_upload_cleans_up(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"Z" * 200_000)
    fake = FakeSSHClient()
    event = threading.Event()
    remote_name = "retrostore-demo-app-1-0-abcdef12.ipa"

    def hook(path: str, written: int) -> None:
        if path.endswith(remote_name) and written > 0:
            event.set()

    fake.write_hook = hook
    backend = make_ssh_backend(fake)
    _t, _s, on_transfer, on_stage = _callbacks()
    with pytest.raises(JobCancelledError):
        backend.install(
            local_path=local,
            remote_filename=remote_name,
            app_title="Demo App",
            app_version="1.0",
            cancel_event=event,
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
    remote_path = f"/var/mobile/Documents/{remote_name}"
    assert fake.sftp is not None
    assert remote_path in fake.sftp.removed
    assert remote_path not in fake.sftp.files
    assert not any(c.startswith("/usr/bin/ipainstaller ") for c, _ in fake.commands)
    assert fake.closed is True


def test_ssh_install_cancelled_before_start_does_nothing(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"payload")
    fake = FakeSSHClient()
    event = threading.Event()
    event.set()
    _t, _s, on_transfer, on_stage = _callbacks()
    with pytest.raises(JobCancelledError):
        make_ssh_backend(fake).install(
            local_path=local,
            remote_filename="retrostore-demo.ipa",
            app_title="Demo",
            app_version=None,
            cancel_event=event,
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
    assert fake.commands == []
    assert fake.closed is True


def test_ssh_install_rejects_insufficient_space_and_invalid_filename(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"payload")
    fake = FakeSSHClient({"FREE_KB": "1"})
    _t, _s, on_transfer, on_stage = _callbacks()
    backend = make_ssh_backend(fake)
    with pytest.raises(DeviceError) as excinfo:
        backend.install(
            local_path=local,
            remote_filename="retrostore-demo.ipa",
            app_title="Demo",
            app_version=None,
            cancel_event=threading.Event(),
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
    assert "Espace insuffisant" in excinfo.value.message
    assert not any(c.startswith("mkdir") for c, _ in fake.commands)

    with pytest.raises(DeviceError) as excinfo2:
        make_ssh_backend(FakeSSHClient()).install(
            local_path=local,
            remote_filename="not-an-ipa.sh",
            app_title="Demo",
            app_version=None,
            cancel_event=threading.Event(),
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
    assert "Nom de fichier distant invalide" in excinfo2.value.message


def test_ssh_install_traversal_filename_is_reduced_to_basename(tmp_path: Path):
    local = tmp_path / "local.ipa"
    local.write_bytes(b"payload")
    fake = FakeSSHClient({"IPA": ""})
    outcome = make_ssh_backend(fake).install(
        local_path=local,
        remote_filename="../../evil.ipa",
        app_title="Demo",
        app_version=None,
        cancel_event=threading.Event(),
        on_transfer=lambda s, t: None,
        on_stage=lambda s, m: None,
    )
    assert outcome.remote_path == "/var/mobile/Documents/evil.ipa"
    assert fake.sftp is not None and "/var/mobile/Documents/evil.ipa" in fake.sftp.files
    assert all(".." not in path for path in fake.sftp.files)
