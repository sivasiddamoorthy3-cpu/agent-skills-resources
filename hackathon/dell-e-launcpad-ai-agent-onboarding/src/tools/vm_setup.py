#!/usr/bin/env python3
"""
VM Setup — Automated software installation and environment configuration.

Connects to a remote VM (Ubuntu or OpenSUSE) via SSH and installs the
development environment as described in the oie-dev-docs repository:
  https://eos2git.cec.lab.emc.com/DTC/oie-dev-docs

Supported operating systems:
  - Ubuntu 24.04 / 22.04 (apt-get based)
  - OpenSUSE Leap 15.x  (zypper based)

The OS is auto-detected on first SSH connection by reading
``/etc/os-release``.  All package names, paths, and commands are
selected from an ``OSConfig`` that matches the detected distro.

Execution phases:
  1. Sequential — system update, CA certs, Git, Docker, Python,
     Java, Maven (package-manager steps that hold a lock).
  2. Parallel — Go binary, Node.js/nvm, kubectl binary, Kafka
     archive.  These independent downloads run concurrently via
     ``asyncio.gather``.
  3. Sequential — clone repo, run make verification targets.

Installed software:
  - System updates & base packages (incl. librdkafka-dev / librdkafka-devel)
  - Dell CA certificates
  - Git (with credential storage)
  - Docker + Docker Compose v2 (with legacy docker-compose shim)
  - Docker cleanup & McAfee port-conflict resolution
  - Python 3 + pip (PEP 668 / RECORD-file workarounds)
  - Java 21 (OpenJDK) + Maven (Dell artifact repos)
  - Go 1.25
  - Node.js (via nvm) + NPM configured for Dell registry
  - kubectl
  - Kafka CLI tools (optional)

Post-install verification (optional):
  - Clone a project repo
  - Run make targets: compile-local, unit-test-local, docker-build, component-test

Usage:
    setup = VMSetup(host, username, password=..., key_path=...)
    await setup.run_full_setup()          # auto-detects OS
    await setup.run_full_setup(os_type="opensuse")  # force OS type
"""

from __future__ import annotations

import asyncio
import base64
import getpass
import json
import logging
import os
import re
import subprocess
import sys
import textwrap
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


# ────────────────────────────────────────────────────────────────────
# Data classes
# ────────────────────────────────────────────────────────────────────

@dataclass
class SetupStep:
    """A single setup step to execute on the VM."""
    name: str
    commands: list[str]
    verify_command: str = ""
    verify_pattern: str = ""   # substring expected in verify output
    optional: bool = False
    max_retries: int = 2
    timeout: int = 0           # per-command timeout in seconds; 0 = use class default
    parallel_group: str = ""   # steps with same non-empty group run concurrently


@dataclass
class SetupResult:
    """Result of the full setup process."""
    success: bool = True
    steps_completed: list[str] = field(default_factory=list)
    steps_failed: list[str] = field(default_factory=list)
    steps_skipped: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)


# ────────────────────────────────────────────────────────────────────
# OS-specific configuration
# ────────────────────────────────────────────────────────────────────

@dataclass
class OSConfig:
    """OS-specific package names, paths, and commands.

    One instance per supported distribution family.
    """
    os_type: str                      # "ubuntu" | "opensuse"
    label: str                        # human-readable, e.g. "Ubuntu"

    # Package manager commands
    pkg_update: str                   # e.g. "apt-get update -y"
    pkg_upgrade: str                  # e.g. "apt-get upgrade -y"
    pkg_install: str                  # e.g. "apt-get install -y"
    pkg_env_prefix: str               # e.g. "DEBIAN_FRONTEND=noninteractive "

    # Package name mapping
    base_packages: str                # space-separated list
    git_package: str                  # "git" on both
    docker_packages: str              # space-separated
    python_packages: str              # space-separated
    java_package_tpl: str             # template with {ver}, e.g. "openjdk-{ver}-jdk"
    maven_package: str                # "maven"

    # Paths
    java_home_tpl: str                # template with {ver}, e.g. "/usr/lib/jvm/java-{ver}-openjdk-amd64"
    ca_cert_dir: str                  # where Dell CA certs are placed
    ca_bundle_path: str               # system CA bundle file
    update_ca_cmd: str                # command to rebuild CA trust store

    # Default SSH user
    default_ssh_user: str             # "ubuntu" | "root"


# ── Pre-defined OS configurations ──

UBUNTU_CONFIG = OSConfig(
    os_type="ubuntu",
    label="Ubuntu",
    pkg_update="apt-get update -y",
    pkg_upgrade="apt-get upgrade -y",
    pkg_install="apt-get install -y",
    pkg_env_prefix="DEBIAN_FRONTEND=noninteractive ",
    base_packages=(
        "curl wget unzip tar gzip ca-certificates gnupg lsb-release "
        "software-properties-common build-essential apt-transport-https "
        "librdkafka-dev sshpass"
    ),
    git_package="git",
    docker_packages="docker.io docker-compose-v2 docker-buildx",
    python_packages="python3 python3-pip python3-venv python3-dev",
    java_package_tpl="openjdk-{ver}-jdk",
    maven_package="maven",
    java_home_tpl="/usr/lib/jvm/java-{ver}-openjdk-amd64",
    ca_cert_dir="/usr/local/share/ca-certificates",
    ca_bundle_path="/etc/ssl/certs/ca-certificates.crt",
    update_ca_cmd="sudo update-ca-certificates",
    default_ssh_user="ubuntu",
)

OPENSUSE_CONFIG = OSConfig(
    os_type="opensuse",
    label="OpenSUSE",
    pkg_update="zypper --non-interactive refresh",
    pkg_upgrade="zypper --non-interactive update -y",
    pkg_install="zypper --non-interactive install -y",
    pkg_env_prefix="",                    # zypper uses --non-interactive flag instead
    base_packages=(
        "curl wget unzip tar gzip ca-certificates gpg2 lsb-release "
        "gcc gcc-c++ make librdkafka-devel sshpass "
        "insserv-compat"
    ),
    git_package="git-core",
    docker_packages="docker docker-compose",
    python_packages="python3 python3-pip python3-virtualenv python3-devel",
    java_package_tpl="java-{ver}-openjdk-devel",
    maven_package="maven",
    java_home_tpl="/usr/lib64/jvm/java-{ver}-openjdk",
    ca_cert_dir="/usr/share/pki/trust/anchors",
    ca_bundle_path="/var/lib/ca-certificates/ca-bundle.pem",
    update_ca_cmd="sudo update-ca-certificates",
    default_ssh_user="root",
)

OS_CONFIGS: dict[str, OSConfig] = {
    "ubuntu": UBUNTU_CONFIG,
    "opensuse": OPENSUSE_CONFIG,
}


def detect_os_type(image_name: str = "") -> str:
    """Guess OS type from a Nexus image name string.

    Returns ``"ubuntu"``, ``"opensuse"``, or ``""`` (unknown).
    """
    name = image_name.lower()
    if "opensuse" in name or "suse" in name or "sles" in name:
        return "opensuse"
    if "ubuntu" in name or "debian" in name:
        return "ubuntu"
    # RHEL / CentOS could be added here in the future
    return ""


def default_ssh_user_for_os(os_type: str) -> str:
    """Return the conventional default SSH username for an OS type."""
    cfg = OS_CONFIGS.get(os_type)
    return cfg.default_ssh_user if cfg else "ubuntu"


# ────────────────────────────────────────────────────────────────────
# SSH helper
# ────────────────────────────────────────────────────────────────────

class SSHClient:
    """Thin wrapper around subprocess + ssh/sshpass for remote commands."""

    def __init__(
        self,
        host: str,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        port: int = 22,
    ):
        self.host = host
        self.username = username
        self.password = password
        self.key_path = key_path
        self.port = port
        self._connected = False

    # ── connection ──────────────────────────────────────────────────

    async def connect(self, timeout: int = 30) -> bool:
        """Test SSH connectivity (and accept host key on first connect).

        Sets ``self._last_connect_err`` to a (rc, stderr) tuple that
        callers (e.g. run_full_setup) can inspect for failure classification.
        """
        logger.info("Testing SSH connection to %s@%s:%d …", self.username, self.host, self.port)
        rc, out, err = await self.run("echo CONNECTION_OK", timeout=timeout)
        self._last_connect_err = (rc, (out + " " + err).strip())
        if rc == 0 and "CONNECTION_OK" in out:
            self._connected = True
            logger.info("SSH connection successful")
            return True
        # Classify the failure
        combined = (out + err).lower()
        if rc == 5 or "permission denied" in combined:
            logger.error("SSH authentication failed (wrong password or access denied)")
        elif "connection refused" in combined:
            logger.error("SSH connection refused — is sshd running on the VM?")
        elif "no route" in combined or "network is unreachable" in combined:
            logger.error("SSH network unreachable — check VM IP and network")
        else:
            logger.error("SSH connection failed: rc=%d  err=%s", rc, err[:300])
        return False

    def is_auth_failure(self, rc: int, err: str) -> bool:
        """Return True if the SSH error indicates an authentication failure."""
        if rc == 5:
            return True
        return "permission denied" in err.lower()

    # ── command execution ───────────────────────────────────────────

    async def run(
        self,
        command: str,
        timeout: int = 600,
        check: bool = False,
        force_tty: bool = False,
        stream: bool = False,
    ) -> tuple[int, str, str]:
        """Run a command on the remote VM via SSH.

        Returns (return_code, stdout, stderr).
        If *check* is True, raises RuntimeError on non-zero exit.
        If *force_tty* is True, allocates a pseudo-terminal (``-tt``)
        which prevents Docker/git from hanging on credential prompts.
        If *stream* is True, prints stdout/stderr in real-time and
        detects credential prompts (password / token / username) so
        the user can respond interactively.
        """
        ssh_opts = [
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=15",
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=60",
            "-p", str(self.port),
        ]

        if force_tty:
            ssh_opts += ["-tt"]

        env = os.environ.copy()

        if self.key_path:
            key = os.path.expanduser(self.key_path)
            ssh_opts += ["-i", key]

        if self.password and not self.key_path:
            # Force password-only auth: disable pubkey to avoid wasting
            # auth attempts with unrelated local SSH keys.
            ssh_opts += [
                "-o", "PubkeyAuthentication=no",
                "-o", "PreferredAuthentications=password,keyboard-interactive",
            ]

        target = f"{self.username}@{self.host}"

        if self.password and not self.key_path:
            # Use SSHPASS env var (safer than -p flag, avoids shell escaping)
            env["SSHPASS"] = self.password
            cmd = ["sshpass", "-e", "ssh"] + ssh_opts + [target, command]
        else:
            cmd = ["ssh"] + ssh_opts + [target, command]

        logger.debug("SSH> %s", command[:200])

        # When streaming, open stdin so we can forward user-entered
        # credentials to the remote process if it prompts for them.
        stdin_mode = asyncio.subprocess.PIPE if stream else None

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=stdin_mode,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )

        if stream:
            rc, stdout, stderr = await self._stream_process(
                proc, command, timeout,
            )
        else:
            try:
                stdout_b, stderr_b = await asyncio.wait_for(
                    proc.communicate(), timeout=timeout,
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                msg = f"Command timed out after {timeout}s: {command[:120]}"
                logger.error(msg)
                if check:
                    raise RuntimeError(msg)
                return -1, "", msg

            stdout = stdout_b.decode(errors="replace")
            stderr = stderr_b.decode(errors="replace")
            rc = proc.returncode or 0

        if rc != 0:
            logger.debug("SSH return code %d for: %s", rc, command[:120])
        if check and rc != 0:
            raise RuntimeError(
                f"Command failed (rc={rc}): {command[:120]}\n"
                f"stderr: {stderr[:500]}"
            )
        return rc, stdout, stderr

    # Patterns that indicate the remote process is asking for
    # credentials.  Checked against lowercased output.
    _CREDENTIAL_PATTERNS = [
        "password for",
        "password:",
        "github password",
        "username for",
        "username:",
        "personal access token",
        "enter passphrase",
        "passphrase for",
        "token:",
        "authentication token",
    ]
    # Patterns that distinguish "needs hidden input" (password/token)
    # from "needs visible input" (username).
    _HIDDEN_PATTERNS = [
        "password", "token", "passphrase", "pat", "secret",
    ]

    async def _stream_process(
        self,
        proc: asyncio.subprocess.Process,
        command: str,
        timeout: int,
    ) -> tuple[int, str, str]:
        """Read stdout/stderr in real-time, detecting credential prompts.

        When the remote process asks for a password, token, or username
        the user is prompted interactively and their response is
        forwarded to the SSH process via stdin.

        Returns (return_code, full_stdout, full_stderr) exactly like
        the non-streaming path so callers don't need to change.
        """
        stdout_lines: list[str] = []
        stderr_lines: list[str] = []
        # Cache credentials entered during this session so the user
        # doesn't have to re-type them on retries.
        cached_creds: dict[str, str] = {}

        async def _drain_interactive(reader, lines, prefix=""):
            """Read output in chunks, printing in real-time.

            Credential prompts typically do NOT end with a newline
            (the process is waiting for input), so we read in small
            chunks with a timeout.  When no data arrives for a few
            seconds and the buffer looks like a prompt, we ask the
            user for their credential.
            """
            buffer = ""
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        reader.read(4096), timeout=5.0,
                    )
                except asyncio.TimeoutError:
                    # No data for 5 s — check if buffer is a prompt
                    if buffer.strip() and proc.stdin:
                        handled = await self._handle_prompt(
                            buffer, proc, cached_creds,
                        )
                        if handled:
                            buffer = ""
                    continue

                if not chunk:
                    # EOF — flush remaining buffer
                    if buffer.strip():
                        lines.append(buffer.rstrip("\r\n"))
                        print(f"       {prefix}{buffer.rstrip()[:200]}")
                        sys.stdout.flush()
                    break

                text = chunk.decode("utf-8", errors="replace")
                buffer += text

                # Emit complete lines and keep the remainder
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.rstrip("\r")
                    lines.append(line)
                    if line.strip():
                        print(f"       {prefix}{line[:200]}")
                        sys.stdout.flush()

        try:
            tasks = [
                asyncio.create_task(
                    _drain_interactive(proc.stdout, stdout_lines)
                ),
                asyncio.create_task(
                    _drain_interactive(proc.stderr, stderr_lines, "[stderr] ")
                ),
            ]
            done, pending = await asyncio.wait(tasks, timeout=timeout)

            if pending:
                for t in pending:
                    t.cancel()
                proc.kill()
                await proc.wait()
                msg = f"Command timed out after {timeout}s: {command[:120]}"
                logger.error(msg)
                return -1, "\n".join(stdout_lines), msg

            await proc.wait()

        except Exception:
            proc.kill()
            await proc.wait()
            raise

        return (
            proc.returncode or 0,
            "\n".join(stdout_lines),
            "\n".join(stderr_lines),
        )

    async def _handle_prompt(
        self,
        buffer: str,
        proc: asyncio.subprocess.Process,
        cached_creds: dict[str, str],
    ) -> bool:
        """Detect a credential prompt in *buffer* and ask the user.

        Returns True if a prompt was detected and handled.
        """
        lower = buffer.strip().lower()
        if not any(p in lower for p in self._CREDENTIAL_PATTERNS):
            return False

        prompt_text = buffer.strip()
        # Determine credential type for caching and display
        is_hidden = any(p in lower for p in self._HIDDEN_PATTERNS)
        cred_type = "password/token" if is_hidden else "username"

        # Check cache — reuse if the same prompt appears again
        cache_key = prompt_text.split(":")[0].strip() if ":" in prompt_text else prompt_text
        if cache_key in cached_creds:
            logger.info("  Re-using cached credential for: %s", cache_key[:60])
            proc.stdin.write(
                (cached_creds[cache_key] + "\n").encode()
            )
            await proc.stdin.drain()
            return True

        # Show the prompt to the user
        print()
        print(f"       ┌─── Credential Required ─────────────────")
        print(f"       │  The remote process is asking for a {cred_type}.")
        print(f"       │  Prompt: {prompt_text[:120]}")
        print(f"       │")
        sys.stdout.flush()

        loop = asyncio.get_event_loop()
        if is_hidden:
            user_input = await loop.run_in_executor(
                None, getpass.getpass,
                f"       │  Enter {cred_type} (hidden): ",
            )
        else:
            user_input = await loop.run_in_executor(
                None, input,
                f"       │  Enter {cred_type}: ",
            )

        print(f"       └──────────────────────────────────────────")
        sys.stdout.flush()

        if user_input:
            cached_creds[cache_key] = user_input
            proc.stdin.write((user_input + "\n").encode())
            await proc.stdin.drain()
        else:
            logger.warning("  Empty credential entered, sending empty line")
            proc.stdin.write(b"\n")
            await proc.stdin.drain()

        return True

    async def run_script(self, script: str, timeout: int = 600) -> tuple[int, str, str]:
        """Run a multi-line bash script on the remote VM."""
        # Escape single quotes and wrap in bash -c
        escaped = script.replace("'", "'\"'\"'")
        return await self.run(f"bash -c '{escaped}'", timeout=timeout)


# ────────────────────────────────────────────────────────────────────
# Dell CA certificate content
# ────────────────────────────────────────────────────────────────────

DELL_ROOT_CA = textwrap.dedent("""\
    -----BEGIN CERTIFICATE-----
    MIIEITCCAwmgAwIBAgIQGRwh4YLNUKpNzFg7nT7QgjANBgkqhkiG9w0BAQsFADCB
    ojELMAkGA1UEBhMCVVMxDjAMBgNVBAgTBVRleGFzMRMwEQYDVQQHEwpSb3VuZCBS
    b2NrMRowGAYDVQQKExFEZWxsIFRlY2hub2xvZ2llczEWMBQGA1UECxMNQ3liZXJz
    ZWN1cml0eTE6MDgGA1UEAxMxRGVsbCBUZWNobm9sb2dpZXMgUm9vdCBDZXJ0aWZp
    Y2F0ZSBBdXRob3JpdHkgMjAxODAeFw0xODA3MjMxNzA3NDVaFw00MzA3MjMxNzE3
    NDRaMIGiMQswCQYDVQQGEwJVUzEOMAwGA1UECBMFVGV4YXMxEzARBgNVBAcTClJv
    dW5kIFJvY2sxGjAYBgNVBAoTEURlbGwgVGVjaG5vbG9naWVzMRYwFAYDVQQLEw1D
    eWJlcnNlY3VyaXR5MTowOAYDVQQDEzFEZWxsIFRlY2hub2xvZ2llcyBSb290IENl
    cnRpZmljYXRlIEF1dGhvcml0eSAyMDE4MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A
    MIIBCgKCAQEAqlQlbFbW7/Iy6wVtPEmfxbRMliJj4S/0vboVuZySAYI7TtMBAaDu
    gBBeKPuKmRD1nUP+T4L0i5KBUFRWq5OvgtDYk8Ig382douSbWe4dwGOvcjNKvbHf
    Iki9cVSvgTjaeOtORYXzMlCLw59JT6FtXFKjlW1GrM+TPbb2rjDLNir0IzDYvPUx
    INXXnxyBSaBvkTipChTnIqXJJG53xEZIb/tK4NE3vcuP5RTFE0AEZmdY9Ka06x8Y
    3X83ifbFZ2ZNTjRYggWdVpXB1PGjlya7FmDyIqlvN9xBdur4QIUhfsefpe8sVE0K
    RAv7IFBKwo5X+zFrfFM9KZGRGQsCBhKWgwIDAQABo1EwTzALBgNVHQ8EBAMCAYYw
    DwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4EFgQU2wDrJV+R+5nGtkgc0GOtX+KntFYw
    EAYJKwYBBAGCNxUBBAMCAQAwDQYJKoZIhvcNAQELBQADggEBAKZ5Su5LLbOXtito
    8OFAkOs/AxuzRPP16E1ZO8VWN8Q4y0RsCbJ7V+R1QAlhd793X1LnEMHYpnXQLPbg
    tWtWcPfoZbVK5zcDCIt4/7XgpCmL6yGGk9SVDkJrZIv+bvlB6P64vR/Fs2BYHaQx
    G2ITb2GN4CrU+UxmieBPMvj12epD23R8HIcarKD/ZRCAR3XAd80v2A5mncxSqdHI
    PzNT/fmlMgiesEl+IjJqc98HCtVAVa2hLsXkiZiLGKZPmS0cbQTsW/sNBE+s5WlG
    Yo++cDfTgqdLiYcTXmx9PPyMwbmzkUr8Mr8dbDBodWSEpVgv6oCej2kGOF6saUAr
    /4YKU4g=
    -----END CERTIFICATE-----""")

DELL_ISSUING_CA_101 = textwrap.dedent("""\
    -----BEGIN CERTIFICATE-----
    MIIFNjCCBB6gAwIBAgITEwAAAAJT0lQwmqXBWgAAAAAAAjANBgkqhkiG9w0BAQsF
    ADCBojELMAkGA1UEBhMCVVMxDjAMBgNVBAgTBVRleGFzMRMwEQYDVQQHEwpSb3Vu
    ZCBSb2NrMRowGAYDVQQKExFEZWxsIFRlY2hub2xvZ2llczEWMBQGA1UECxMNQ3li
    ZXJzZWN1cml0eTE6MDgGA1UEAxMxRGVsbCBUZWNobm9sb2dpZXMgUm9vdCBDZXJ0
    aWZpY2F0ZSBBdXRob3JpdHkgMjAxODAeFw0xODExMTQyMTI2MzVaFw0yNTExMTQy
    MTM2MzVaMHkxCzAJBgNVBAYTAlVTMQ4wDAYDVQQIEwVUZXhhczETMBEGA1UEBxMK
    Um91bmQgUm9jazEaMBgGA1UEChMRRGVsbCBUZWNobm9sb2dpZXMxKTAnBgNVBAMT
    IERlbGwgVGVjaG5vbG9naWVzIElzc3VpbmcgQ0EgMTAxMIIBIjANBgkqhkiG9w0B
    AQEFAAOCAQ8AMIIBCgKCAQEAs1ijUZedCGDMDz4vpkxEO2JRi7Q3f5WE8m8emZFX
    0393V+ekbyJZnEB3RLLPJiIy+YDgctJMLU51GenChujMJklk7gk+SKwqL+2p30vJ
    Dpwz7Lsl7Cjn3v1vQ5AxEHkkUKL0H6NsRZ7uJKrPsH1cVvQtcpgZCg4ghdGB92wE
    AIlSVYRPN07T/QkmD3Eb4iCOuokBSj4KljIlRmpxprEN7hKyUv002COvN5S6zXMs
    9GFPdnbTEaiZpFPtRF+ZZn0ub0i16Us0IRE60xHEllWyKWJYNhiW+srztLR/eP6a
    1J4EIImvNz32pxrKDbIeQZxQAH9FVQqJpssSgN8LJzNXnwIDAQABo4IBizCCAYcw
    EAYJKwYBBAGCNxUBBAMCAQAwHQYDVR0OBBYEFFMMA1Bxc/rE7FFTjEUrbcpgVpO2
    MBEGA1UdIAQKMAgwBgYEVR0gADAZBgkrBgEEAYI3FAIEDB4KAFMAdQBiAEMAQTAL
    BgNVHQ8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAfBgNVHSMEGDAWgBTbAOslX5H7
    mca2SBzQY61f4qe0VjBtBgNVHR8EZjBkMGKgYKBehlxodHRwOi8vY3JsLmRlbGwu
    Y29tL2ludC9yb290L0RlbGwlMjBUZWNobm9sb2dpZXMlMjBSb290JTIwQ2VydGlm
    aWNhdGUlMjBBdXRob3JpdHklMjAyMDE4LmNybDB4BggrBgEFBQcBAQRsMGowaAYI
    KwYBBQUHMAKGXGh0dHA6Ly9haWEuZGVsbC5jb20vaW50L3Jvb3QvRGVsbCUyMFRl
    Y2hub2xvZ2llcyUyMFJvb3QlMjBDZXJ0aWZpY2F0ZSUyMEF1dGhvcml0eSUyMDIw
    MTguY3J0MA0GCSqGSIb3DQEBCwUAA4IBAQCAJoPC4DTuxgC/wAHcHHvstGfiP/sB
    /moVVdyOabZ7jSk+Pr2UjBPsALcfnwEsqxeL25J5Hn112baDTnVvrcymdqo9gD/5
    tkrWUOWwrvzuwCuB082qHcbWdaOJtoLyuYdobPDktShKc43Oprv7G19TL3ccCmMJ
    CPWGh4uv0D5vZnOh0T3wA591Gok6wJAKlXU3GCl5hiPII0j84DXE1kVDDSvDSF82
    syl1wzha6gYe8s0S64NiB9eWofwJEHhZlam86+N6WQm1qBHdJ4kix5ndaa9sUJYG
    ldHZZdACf5Cg9+/f/5sBiSpua0Id87TmKHu2Cm51LwAiLLbJYvexZbXz
    -----END CERTIFICATE-----""")


# ────────────────────────────────────────────────────────────────────
# Maven settings.xml content (Dell artifact repositories)
# ────────────────────────────────────────────────────────────────────

MAVEN_SETTINGS_XML = textwrap.dedent("""\
    <?xml version="1.0" encoding="UTF-8"?>
    <settings xsi:schemaLocation="http://maven.apache.org/SETTINGS/1.1.0 http://maven.apache.org/xsd/settings-1.1.0.xsd"
        xmlns="http://maven.apache.org/SETTINGS/1.1.0"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
      <profiles>
        <profile>
        <repositories>
          <repository>
            <id>snapshots</id>
            <name>ausplartifact01.us.dell.com-snapshots</name>
            <url>https://dcsartifacts.dell.com/artifactory/libs-snapshot-local</url>
          </repository>
          <repository>
            <id>central</id>
            <name>ausplartifact01.us.dell.com-releases</name>
            <url>https://dcsartifacts.dell.com/artifactory/libs-release-local</url>
          </repository>
          <repository>
            <id>apex-maven</id>
            <name>apex-maven</name>
            <url>https://amaas-eos-drm2.cec.lab.emc.com/artifactory/apex-maven</url>
          </repository>
        </repositories>
        <pluginRepositories>
          <pluginRepository>
            <snapshots><enabled>false</enabled></snapshots>
            <id>central</id>
            <name>UnityCloud_builds_all</name>
            <url>https://amaas-eos-mw1.cec.lab.emc.com:443/artifactory/UnityCloud_builds_all</url>
          </pluginRepository>
          <pluginRepository>
            <snapshots />
            <id>snapshots</id>
            <name>UnityCloud_builds_all</name>
            <url>https://amaas-eos-mw1.cec.lab.emc.com:443/artifactory/UnityCloud_builds_all</url>
          </pluginRepository>
          <pluginRepository>
            <id>apex-maven</id>
            <url>https://amaas-eos-drm2.cec.lab.emc.com/artifactory/apex-maven</url>
            <snapshots><enabled>true</enabled></snapshots>
          </pluginRepository>
        </pluginRepositories>
          <id>artifactory</id>
        </profile>
      </profiles>
      <activeProfiles>
        <activeProfile>artifactory</activeProfile>
      </activeProfiles>
    </settings>""")


# ────────────────────────────────────────────────────────────────────
# VMSetup class
# ────────────────────────────────────────────────────────────────────

class VMSetup:
    """Orchestrates automated software installation on a remote VM.

    Supports Ubuntu (apt-get) and OpenSUSE (zypper).  The OS is auto-
    detected from ``/etc/os-release`` on the first SSH connection unless
    *os_type* is passed explicitly.
    """

    DEFAULT_REPO_URL = "https://eos2git.cec.lab.emc.com/DCM/auto-onboarding-service-dtmi.git"
    DEFAULT_CMD_TIMEOUT = int(os.environ.get("VM_SETUP_CMD_TIMEOUT_SECS", "600"))
    DEFAULT_LONG_TIMEOUT = int(os.environ.get("VM_SETUP_LONG_TIMEOUT_SECS", "3600"))
    DEFAULT_DOCKER_BUILD_TIMEOUT = int(os.environ.get("VM_SETUP_DOCKER_BUILD_TIMEOUT_SECS", "900"))
    DEFAULT_CHECKPOINT_FILE = "setup_checkpoint.json"

    # ── Configurable software versions (overridable via env) ─────────
    DEFAULT_GO_VERSION = os.environ.get("VM_GO_VERSION", "1.25.5")
    DEFAULT_JAVA_VERSION = os.environ.get("VM_JAVA_VERSION", "21")
    DEFAULT_NVM_VERSION = os.environ.get("VM_NVM_VERSION", "0.40.1")
    DEFAULT_KUBECTL_VERSION = os.environ.get("VM_KUBECTL_VERSION", "1.30.0")
    DEFAULT_KAFKA_VERSION = os.environ.get("VM_KAFKA_VERSION", "2.8.2")
    DEFAULT_KAFKA_SCALA_VERSION = os.environ.get("VM_KAFKA_SCALA_VERSION", "2.13")

    def __init__(
        self,
        host: str,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        port: int = 22,
        git_username: str = "",
        git_token: str = "",
        git_email: str = "",
        git_fullname: str = "",
        repo_url: str = "",
        verify_repo: bool = False,
        default_timeout: int = 0,
        checkpoint_dir: str = "",
        os_type: str = "",
        docker_registry_url: str = "",
        docker_registry_username: str = "",
        docker_registry_password: str = "",
    ):
        self.ssh = SSHClient(host, username, password, key_path, port)
        self.git_username = git_username
        self.git_token = git_token
        self.git_email = git_email
        self.git_fullname = git_fullname
        self.repo_url = repo_url or ""
        self.verify_repo = verify_repo
        self.default_timeout = default_timeout if default_timeout > 0 else self.DEFAULT_CMD_TIMEOUT
        self.result = SetupResult()

        # Docker registry credentials — used for ``docker login`` so
        # that ``docker compose pull`` can fetch images from private
        # registries (e.g. Dell Artifactory) without hanging on a
        # credential prompt.
        self.docker_registry_url = (
            docker_registry_url
            or os.environ.get("DOCKER_REGISTRY_URL", "")
        )
        self.docker_registry_username = (
            docker_registry_username
            or os.environ.get("DOCKER_REGISTRY_USERNAME", "")
        )
        self.docker_registry_password = (
            docker_registry_password
            or os.environ.get("DOCKER_REGISTRY_PASSWORD", "")
        )

        # OS type — set explicitly or auto-detected later via SSH
        self._os_type = os_type.lower().strip() if os_type else ""
        self._os_config: Optional[OSConfig] = OS_CONFIGS.get(self._os_type)

        # Software versions (instance copies so callers *could* override)
        self.go_version = self.DEFAULT_GO_VERSION
        self.java_version = self.DEFAULT_JAVA_VERSION
        self.nvm_version = self.DEFAULT_NVM_VERSION
        self.kubectl_version = self.DEFAULT_KUBECTL_VERSION
        self.kafka_version = self.DEFAULT_KAFKA_VERSION
        self.kafka_scala_version = self.DEFAULT_KAFKA_SCALA_VERSION

        # Checkpoint file lives next to the calling script
        cp_dir = checkpoint_dir or os.path.dirname(os.path.abspath(__file__))
        self._checkpoint_path = os.path.join(cp_dir, self.DEFAULT_CHECKPOINT_FILE)

    # ── Checkpoint persistence ────────────────────────────────────────

    def _load_checkpoint(self) -> dict:
        """Load checkpoint data from disk. Returns empty dict if not found."""
        try:
            with open(self._checkpoint_path) as f:
                data = json.load(f)
            # Only use checkpoint for the same VM host
            if data.get("vm_host") == self.ssh.host:
                return data
            logger.info("Checkpoint is for a different host (%s vs %s), ignoring",
                        data.get("vm_host"), self.ssh.host)
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            pass
        return {}

    def _save_checkpoint(self, steps_done: list[str], steps_failed: list[str]):
        """Persist current progress to disk after each step."""
        data = {
            "vm_host": self.ssh.host,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "steps_completed": steps_done,
            "steps_failed": steps_failed,
        }
        try:
            with open(self._checkpoint_path, "w") as f:
                json.dump(data, f, indent=2)
        except OSError as exc:
            logger.warning("Could not write checkpoint: %s", exc)

    def _clear_checkpoint(self):
        """Remove checkpoint file after a fully successful run."""
        try:
            os.remove(self._checkpoint_path)
        except FileNotFoundError:
            pass

    @property
    def checkpoint_path(self) -> str:
        """Public accessor so callers can display / check the path."""
        return self._checkpoint_path

    # ── OS detection via SSH ──────────────────────────────────────────

    @property
    def os_type(self) -> str:
        """Return the detected / configured OS type."""
        return self._os_type

    @property
    def os_config(self) -> OSConfig:
        """Return the active OSConfig (falls back to Ubuntu if unset)."""
        return self._os_config or UBUNTU_CONFIG

    async def _detect_os_via_ssh(self) -> str:
        """Read ``/etc/os-release`` on the VM and return 'ubuntu' or 'opensuse'.

        Falls back to ``"ubuntu"`` if detection fails.
        """
        rc, out, _ = await self.ssh.run("cat /etc/os-release 2>/dev/null", timeout=15)
        if rc != 0:
            logger.warning("Could not read /etc/os-release — defaulting to ubuntu")
            return "ubuntu"

        out_lower = out.lower()
        if "opensuse" in out_lower or "suse" in out_lower or "sles" in out_lower:
            return "opensuse"
        if "ubuntu" in out_lower or "debian" in out_lower:
            return "ubuntu"

        # Try ID= field explicitly
        for line in out.splitlines():
            if line.startswith("ID="):
                distro_id = line.split("=", 1)[1].strip().strip('"').lower()
                if "suse" in distro_id or "sles" in distro_id:
                    return "opensuse"
                if distro_id in ("ubuntu", "debian"):
                    return "ubuntu"

        logger.warning("Unknown OS in /etc/os-release — defaulting to ubuntu")
        return "ubuntu"

    async def _ensure_os_detected(self):
        """Detect OS if not already known and set self._os_config."""
        if self._os_config:
            return
        if not self._os_type:
            self._os_type = await self._detect_os_via_ssh()
            logger.info("Auto-detected OS: %s", self._os_type)
        self._os_config = OS_CONFIGS.get(self._os_type, UBUNTU_CONFIG)

    # ── Probe-based detection ─────────────────────────────────────────

    async def _probe_step_done(self, step: SetupStep) -> bool:
        """Check if a step is already satisfied by running its verify_command.

        Returns True only when the step has a verify_command *and* the
        expected pattern is found in the output.
        """
        if not step.verify_command or not step.verify_pattern:
            return False
        rc, out, _ = await self.ssh.run(step.verify_command, timeout=30)
        if rc == 0 and step.verify_pattern.lower() in out.lower():
            logger.info("  [%s] Probe: already satisfied", step.name)
            return True
        return False

    # ── Progress display helpers ──────────────────────────────────────

    @staticmethod
    def _progress_bar(current: int, total: int, width: int = 30) -> str:
        """Return a text progress bar like: [==============··············] 47%"""
        pct = int(current / total * 100) if total else 0
        filled = int(width * current / total) if total else 0
        bar = "=" * filled + "·" * (width - filled)
        return f"[{bar}] {pct:3d}%"

    def _print_step_header(self, idx: int, total: int, name: str):
        """Print the step header with progress bar."""
        bar = self._progress_bar(idx - 1, total)
        print(f"\n  {bar}  Step {idx}/{total}: {name}")
        print(f"  {'─' * 58}")

    def _print_step_result(self, idx: int, total: int, name: str, status: str):
        """Print the step result with updated progress bar."""
        bar = self._progress_bar(idx, total)
        label = {
            "ok": "OK",
            "skip": "SKIPPED (optional)",
            "fail": "FAILED",
            "resumed": "SKIPPED (already done)",
        }[status]
        marker = {
            "ok": "[+]",
            "skip": "[-]",
            "fail": "[!]",
            "resumed": "[=]",
        }[status]
        print(f"  {bar}  {marker} {name} — {label}")

    # ── Public API ──────────────────────────────────────────────────

    async def run_full_setup(self, password_callback=None, resume: bool = True) -> SetupResult:
        """Run all setup steps in order. Returns a SetupResult.

        *password_callback* — optional callable() that returns a new
        password string.  Called when SSH auth fails so the user can
        re-enter the password.

        *resume* — when True (default), loads the checkpoint file and
        skips steps that were already completed in a prior run.  Steps
        that have a ``verify_command`` are also probed on the VM so
        they are skipped even without a checkpoint (e.g. after the
        checkpoint file was deleted).
        """
        print("\n  =============================================")
        print("  VM Environment Setup — Starting")
        print("  =============================================\n")

        # Ensure SSH connectivity first.
        # On auth failure, let the user re-enter the password.
        connected = False
        for attempt in range(5):
            if await self.ssh.connect():
                connected = True
                break

            # Inspect the failure reason from connect()
            rc, err = getattr(self.ssh, "_last_connect_err", (1, ""))
            if self.ssh.is_auth_failure(rc, err):
                print("\n     Authentication failed — wrong password or access denied.")
                if password_callback and attempt < 4:
                    new_pw = password_callback()
                    if new_pw:
                        self.ssh.password = new_pw
                        print("     Retrying with new password …")
                        continue
                    else:
                        print("     No password provided — aborting.")
                        break
                elif attempt < 4:
                    print("     Please check your credentials.")
                    break
            else:
                wait = 10 * (attempt + 1)
                logger.info("SSH not ready, retrying in %ds (attempt %d/5)", wait, attempt + 1)
                print(f"     SSH not ready — retrying in {wait}s (attempt {attempt + 1}/5)")
                await asyncio.sleep(wait)

        if not connected:
            msg = f"Cannot connect to VM at {self.ssh.host}"
            print(f"\n  {msg}")
            self.result.success = False
            self.result.log.append(msg)
            return self.result

        # ── Detect OS type ──
        await self._ensure_os_detected()
        cfg = self.os_config
        print(f"  Detected OS: {cfg.label} ({cfg.os_type})")

        steps = self._build_steps()
        total = len(steps)

        # ── Load checkpoint for resume ──
        checkpoint = self._load_checkpoint() if resume else {}
        cp_done: set[str] = set(checkpoint.get("steps_completed", []))
        if cp_done:
            print(f"  Resuming — {len(cp_done)} step(s) previously completed")
            print(f"  Checkpoint: {self._checkpoint_path}\n")

        # Track completed / failed across the run (start from checkpoint)
        all_done: list[str] = list(cp_done)
        all_failed: list[str] = []

        print(f"  {self._progress_bar(0, total)}  Starting ({total} steps)\n")

        idx = 0  # index into *steps*
        step_num = 0  # 1-based display counter

        while idx < len(steps):
            step = steps[idx]

            # ── Parallel group? ──
            if step.parallel_group:
                group_name = step.parallel_group
                group_steps: list[SetupStep] = []
                while idx < len(steps) and steps[idx].parallel_group == group_name:
                    group_steps.append(steps[idx])
                    idx += 1

                await self._execute_parallel_group(
                    group_steps, step_num, total,
                    cp_done, all_done, all_failed, resume,
                )
                step_num += len(group_steps)
                # Save checkpoint after the whole parallel group
                self._save_checkpoint(all_done, all_failed)
                continue

            # ── Sequential step ──
            idx += 1
            step_num += 1

            # ── Skip logic ──
            skip_reason = ""
            if step.name in cp_done:
                skip_reason = "checkpoint"
            elif resume and await self._probe_step_done(step):
                skip_reason = "probe"
                # Record in our running list so checkpoint is updated
                if step.name not in all_done:
                    all_done.append(step.name)

            if skip_reason:
                self.result.steps_completed.append(step.name)
                self._print_step_result(step_num, total, step.name, "resumed")
                # Save checkpoint after every step so progress is not lost
                self._save_checkpoint(all_done, all_failed)
                continue

            # ── Normal execution ──
            self._print_step_header(step_num, total, step.name)
            success = await self._execute_step(step)
            if success:
                self.result.steps_completed.append(step.name)
                all_done.append(step.name)
                self._print_step_result(step_num, total, step.name, "ok")
            elif step.optional:
                self.result.steps_skipped.append(step.name)
                self._print_step_result(step_num, total, step.name, "skip")
            else:
                self.result.steps_failed.append(step.name)
                all_failed.append(step.name)
                self._print_step_result(step_num, total, step.name, "fail")

            # Save checkpoint after every step so progress is not lost
            self._save_checkpoint(all_done, all_failed)

        self.result.success = len(self.result.steps_failed) == 0

        # On full success, clear the checkpoint file
        if self.result.success:
            self._clear_checkpoint()

        # Final summary
        final_bar = self._progress_bar(total, total)
        print(f"\n  {final_bar}")
        print()
        print("  =============================================")
        print("  VM Environment Setup — Summary")
        print("  =============================================")
        print(f"  Completed : {len(self.result.steps_completed)}/{total}")
        print(f"  Failed    : {len(self.result.steps_failed)}/{total}")
        print(f"  Skipped   : {len(self.result.steps_skipped)}/{total}")
        if self.result.steps_failed:
            print(f"\n  Failed steps:")
            for s in self.result.steps_failed:
                print(f"    [!] {s}")
            print(f"\n  To retry, run the setup again — completed steps will be skipped automatically.")
            print(f"  Checkpoint saved: {self._checkpoint_path}")
        if self.result.steps_completed:
            print(f"\n  Completed steps:")
            for s in self.result.steps_completed:
                print(f"    [+] {s}")
        print()

        return self.result

    # ── Step execution with retry ──────────────────────────────────

    @staticmethod
    def _cmd_label(cmd: str, max_len: int = 60) -> str:
        """Derive a short, readable label from a shell command."""
        # Strip sudo / DEBIAN_FRONTEND / zypper noise
        label = cmd.strip()
        for prefix in ("sudo ", "DEBIAN_FRONTEND=noninteractive ",
                        "PIP_BREAK_SYSTEM_PACKAGES=1 ",
                        "ZYPP_NONINTERACTIVE=1 "):
            label = label.replace(prefix, "")
        # Collapse multi-line
        label = label.split("\n")[0].strip()
        if len(label) > max_len:
            label = label[:max_len - 3] + "..."
        return label

    async def _execute_step(self, step: SetupStep) -> bool:
        """Execute a setup step with retry logic."""
        cmd_total = len(step.commands)
        step_timeout = step.timeout if step.timeout > 0 else self.default_timeout
        # Allocate a TTY for long-running steps (docker-build, component-test)
        # so that Docker / git inside containers don't hang on credential prompts.
        use_tty = step.timeout > self.default_timeout
        # Stream output in real-time for long-running steps so the user
        # can follow along and see exactly where a build gets stuck.
        use_stream = step.timeout > self.default_timeout
        for attempt in range(1, step.max_retries + 1):
            try:
                all_ok = True
                for cmd_idx, cmd in enumerate(step.commands, 1):
                    label = self._cmd_label(cmd)
                    if cmd_total > 1:
                        print(f"       ({cmd_idx}/{cmd_total}) {label}")
                    else:
                        print(f"       {label}")
                    logger.info("  [%s] Running: %s", step.name, cmd[:120])
                    rc, out, err = await self.ssh.run(
                        cmd, timeout=step_timeout, force_tty=use_tty,
                        stream=use_stream,
                    )

                    # Log output (truncated) — skip when streaming
                    # already printed everything in real-time.
                    if not use_stream:
                        if out.strip():
                            for line in out.strip().split("\n")[-5:]:
                                logger.info("    stdout> %s", line[:200])
                        if err.strip() and rc != 0:
                            for line in err.strip().split("\n")[-5:]:
                                logger.warning("    stderr> %s", line[:200])

                    if rc != 0:
                        # Some commands fail on re-run (e.g. group already exists)
                        # Check if it's a benign failure
                        benign = any(p in (out + err).lower() for p in [
                            "already exists", "already installed",
                            "already the newest", "is already",
                            "nothing to configure", "no changes",
                        ])
                        if not benign:
                            all_ok = False
                            logger.warning("  [%s] Command failed (rc=%d): %s",
                                           step.name, rc, cmd[:120])
                            break

                if all_ok and step.verify_command:
                    print(f"       Verifying ...")
                    rc, out, err = await self.ssh.run(step.verify_command)
                    if step.verify_pattern and step.verify_pattern.lower() not in out.lower():
                        logger.warning("  [%s] Verification failed: expected '%s' in output",
                                       step.name, step.verify_pattern)
                        all_ok = False

                if all_ok:
                    return True

                if attempt < step.max_retries:
                    logger.info("  [%s] Retrying (attempt %d/%d) …",
                                step.name, attempt + 1, step.max_retries)
                    print(f"       Retrying (attempt {attempt + 1}/{step.max_retries}) ...")
                    await asyncio.sleep(5)

            except Exception as exc:
                logger.error("  [%s] Error: %s", step.name, exc)
                if attempt < step.max_retries:
                    await asyncio.sleep(5)

        return False

    # ── Parallel group execution ──────────────────────────────────

    async def _execute_parallel_group(
        self,
        group_steps: list[SetupStep],
        step_offset: int,
        total: int,
        cp_done: set[str],
        all_done: list[str],
        all_failed: list[str],
        resume: bool,
    ) -> None:
        """Execute a group of independent steps concurrently.

        Each step runs as its own ``asyncio`` task over a separate SSH
        session.  Results are collected via ``asyncio.gather`` and the
        ``self.result`` / *all_done* / *all_failed* lists are updated
        once all tasks complete.

        Parameters match the loop variables in ``run_full_setup`` so
        that checkpoint bookkeeping is consistent.
        """
        start_num = step_offset + 1
        end_num = step_offset + len(group_steps)
        bar = self._progress_bar(step_offset, total)

        print(f"\n  {bar}  Steps {start_num}-{end_num}/{total}: "
              f"Parallel ({len(group_steps)} tools)")
        for gs in group_steps:
            print(f"    \u2192 {gs.name}")
        print()

        t0 = time.monotonic()

        async def _run_one(step: SetupStep) -> tuple[str, str]:
            """Execute *step* and return ``(name, status_tag)``."""
            # Skip if checkpoint says it's done
            if step.name in cp_done:
                return (step.name, "resumed")
            # Skip if probe shows it's already satisfied
            if resume and await self._probe_step_done(step):
                if step.name not in all_done:
                    all_done.append(step.name)
                return (step.name, "probed")
            # Actually run the step
            success = await self._execute_step(step)
            if success:
                return (step.name, "ok")
            return (step.name, "skip" if step.optional else "fail")

        tasks = [_run_one(s) for s in group_steps]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        elapsed = time.monotonic() - t0

        for step, result in zip(group_steps, results):
            step_num = step_offset + group_steps.index(step) + 1
            if isinstance(result, BaseException):
                self.result.steps_failed.append(step.name)
                all_failed.append(step.name)
                self._print_step_result(step_num, total, step.name, "fail")
                logger.error("  [%s] Exception: %s", step.name, result)
            else:
                name, status = result
                if status in ("resumed", "probed"):
                    self.result.steps_completed.append(name)
                    self._print_step_result(step_num, total, name, "resumed")
                elif status == "ok":
                    self.result.steps_completed.append(name)
                    all_done.append(name)
                    self._print_step_result(step_num, total, name, "ok")
                elif status == "skip":
                    self.result.steps_skipped.append(name)
                    self._print_step_result(step_num, total, name, "skip")
                else:  # "fail"
                    self.result.steps_failed.append(name)
                    all_failed.append(name)
                    self._print_step_result(step_num, total, name, "fail")

        bar = self._progress_bar(end_num, total)
        print(f"\n  {bar}  Parallel group done ({elapsed:.0f}s)")

    # ── Build the list of setup steps ──────────────────────────────

    def _build_steps(self) -> list[SetupStep]:
        """Build the ordered list of setup steps.

        Commands are generated from ``self.os_config`` so the same logic
        works for both Ubuntu (apt-get) and OpenSUSE (zypper).

        Steps 1–7 run **sequentially** (they involve the package
        manager which holds a lock, or have ordering dependencies).

        Steps 8–11 (Go, Node.js, kubectl, Kafka) are tagged with
        ``parallel_group="tool_downloads"`` because they only fetch
        pre-built binaries / archives via curl/wget — no package-manager
        interaction and no dependency on each other.  ``run_full_setup``
        executes them concurrently via ``asyncio.gather``.

        Steps 12+ (repo clone & make targets) run sequentially again.
        """
        steps: list[SetupStep] = []

        cfg = self.os_config  # shorthand

        # Shorthand aliases for version strings
        _java = self.java_version           # e.g. "21"
        _go = self.go_version               # e.g. "1.25.5"
        _go_major = _go.rsplit(".", 1)[0]   # e.g. "1.25"
        _nvm = self.nvm_version             # e.g. "0.40.1"
        _kubectl = self.kubectl_version     # e.g. "1.30.0"
        _kafka = self.kafka_version         # e.g. "2.8.2"
        _kscala = self.kafka_scala_version  # e.g. "2.13"
        _java_home = cfg.java_home_tpl.format(ver=_java)

        # Helper to build a "sudo [env_prefix] pkg_manager install ..." command
        def _pkg_install(packages: str) -> str:
            return f"sudo {cfg.pkg_env_prefix}{cfg.pkg_install} {packages}"

        # Parallel group tag — only for binary-download steps (8–11)
        PG = "tool_downloads"

        # ── 1. System update & base packages ──
        steps.append(SetupStep(
            name="System update & base packages",
            commands=[
                f"sudo {cfg.pkg_env_prefix}{cfg.pkg_update}",
                f"sudo {cfg.pkg_env_prefix}{cfg.pkg_upgrade}",
                _pkg_install(cfg.base_packages),
            ],
        ))

        # ── 2. Dell CA certificates ──
        _ca_dir = cfg.ca_cert_dir
        steps.append(SetupStep(
            name="Dell CA certificates",
            commands=[
                f"sudo mkdir -p {_ca_dir}",
                f"echo '{DELL_ROOT_CA}' | sudo tee {_ca_dir}/dell_root_ca.crt > /dev/null",
                f"echo '{DELL_ISSUING_CA_101}' | sudo tee {_ca_dir}/dell_root_ca_101.crt > /dev/null",
                cfg.update_ca_cmd,
            ],
            verify_command=f"ls {_ca_dir}/dell_root_ca.crt",
            verify_pattern="dell_root_ca.crt",
        ))

        # ── 3. Git ──
        steps.append(SetupStep(
            name="Git installation",
            commands=[
                _pkg_install(cfg.git_package),
            ],
            verify_command="git --version",
            verify_pattern="git version",
        ))

        # ── 3b. Git credential configuration ──
        # We set up credentials in MULTIPLE ways to cover all possible
        # git access paths — host-side, inside Docker builds, go mod
        # download, maven, etc.
        if self.git_username and self.git_token:
            _gu = self.git_username
            _gt = self.git_token
            git_cmds = [
                # 1. Standard git credential store (host-side)
                "git config --global credential.helper store",
                # Use base64 to safely write credentials regardless of
                # special characters in the username or token.
                "echo '{}' | base64 -d > ~/.git-credentials && chmod 600 ~/.git-credentials".format(
                    base64.b64encode(
                        f"https://{_gu}:{_gt}@eos2git.cec.lab.emc.com\n".encode()
                    ).decode()
                ),

                # 2. ~/.netrc — many tools (curl, wget, Go, git on
                #    some platforms) read this for auth.  We write
                #    entries for eos2git.  This also works inside
                #    Docker containers when the file is mounted.
                "echo '{}' | base64 -d > ~/.netrc && chmod 600 ~/.netrc".format(
                    base64.b64encode(
                        f"machine eos2git.cec.lab.emc.com\nlogin {_gu}\npassword {_gt}\n".encode()
                    ).decode()
                ),

                # 3. GIT_ASKPASS helper — a tiny script that prints
                #    the token when git asks for a password.  This
                #    prevents *any* interactive prompt, even from
                #    credential helpers or inside Docker builds where
                #    GIT_TERMINAL_PROMPT may not be honoured.
                #    We base64-encode the script to avoid quoting
                #    issues if the token contains special characters.
                "echo '{}' | base64 -d > ~/git-askpass.sh && chmod +x ~/git-askpass.sh".format(
                    base64.b64encode(
                        f'#!/bin/sh\necho "{_gt}"\n'.encode()
                    ).decode()
                ),

                # 4. Global git config — GIT_ASKPASS + URL rewriting
                "git config --global core.askPass ~/git-askpass.sh",
                f'git config --global url."https://{_gu}:{_gt}@eos2git.cec.lab.emc.com/".insteadOf "https://eos2git.cec.lab.emc.com/"',
            ]
            if self.git_email:
                git_cmds.append(f'git config --global user.email "{self.git_email}"')
            if self.git_fullname:
                git_cmds.append(f'git config --global user.name "{self.git_fullname}"')
            steps.append(SetupStep(
                name="Git credential configuration",
                commands=git_cmds,
                optional=True,
            ))

        # ── 4. Docker + Docker Compose + Buildx ──
        docker_cmds = [
            # Install Docker engine + Compose + Buildx
            _pkg_install(cfg.docker_packages),
            "sudo systemctl enable docker",
            "sudo systemctl start docker",
            "sudo usermod -aG docker $USER || true",
            # Create a `docker-compose` shim so Makefiles that call
            # the legacy v1 command still work with Compose v2.
            r"""sudo sh -c 'printf "#!/bin/sh\nexec docker compose \"\$@\"\n" > /usr/local/bin/docker-compose && chmod +x /usr/local/bin/docker-compose'""",
            # Ensure buildx plugin is available — if the distro package
            # didn't include it, install from GitHub releases.
            'docker buildx version > /dev/null 2>&1 || { '
            'BUILDX_VER=$(curl -fsSL https://api.github.com/repos/docker/buildx/releases/latest 2>/dev/null '
            '| grep -oP \'"tag_name":\\s*"\\Kv[^"]+\' || echo "v0.21.1"); '
            'mkdir -p ~/.docker/cli-plugins; '
            'curl -fsSL "https://github.com/docker/buildx/releases/download/${BUILDX_VER}/buildx-${BUILDX_VER}.linux-amd64" '
            '-o ~/.docker/cli-plugins/docker-buildx && '
            'chmod +x ~/.docker/cli-plugins/docker-buildx; }',
        ]
        # OpenSUSE may need the docker group created explicitly
        if cfg.os_type == "opensuse":
            docker_cmds.insert(1, "sudo groupadd -f docker")
        steps.append(SetupStep(
            name="Docker + Compose + Buildx installation",
            commands=docker_cmds,
            verify_command="docker compose version 2>&1 && docker buildx version 2>&1",
            verify_pattern="docker compose",
        ))

        # ── 4b. Docker cleanup & port conflicts ──
        # Stop/remove stale containers and free ports held by system
        # services.  McAfee/Trellix agent (macmnsvc) commonly binds
        # port 8081 which conflicts with docker-compose test setups.
        steps.append(SetupStep(
            name="Docker cleanup & free ports",
            commands=[
                # Remove leftover containers from previous runs
                "docker ps -aq | xargs -r docker rm -f || true",
                "docker network prune -f || true",
                # Stop McAfee/Trellix agent — it grabs port 8081
                "sudo /opt/McAfee/agent/scripts/ma stop 2>/dev/null "
                "|| sudo systemctl stop mcafee.ma 2>/dev/null "
                "|| true",
                # Disable it so it doesn't reclaim the port on reboot
                "sudo systemctl disable mcafee.ma 2>/dev/null || true",
            ],
            optional=True,
        ))

        # ── 4c. Docker registry login ──
        # If private Docker registry credentials are provided, log in
        # so that ``docker compose pull`` / ``docker build`` can fetch
        # base images without hanging on a credential prompt.
        if self.docker_registry_url and self.docker_registry_username:
            _dr_url = self.docker_registry_url
            _dr_user = self.docker_registry_username
            _dr_pass = self.docker_registry_password
            steps.append(SetupStep(
                name="Docker registry login",
                commands=[
                    f"echo '{_dr_pass}' | docker login {_dr_url} "
                    f"-u '{_dr_user}' --password-stdin",
                ],
                verify_command=f"docker system info 2>/dev/null | grep -i 'Registry.*{_dr_url}' "
                               f"|| grep '{_dr_url}' ~/.docker/config.json 2>/dev/null",
                optional=True,
            ))

        # ── 5. Python 3 + pip ──
        python_cmds = [
            _pkg_install(cfg.python_packages),
            # PEP 668: newer distros mark system Python as "externally
            # managed" and block bare `pip install`.  Fix both problems
            # globally via /etc/pip.conf:
            r"""printf '[install]\nbreak-system-packages = true\nignore-installed = true\n' | sudo tee /etc/pip.conf > /dev/null""",
            # Also export the env var for tools that read it
            r"""grep -q 'PIP_BREAK_SYSTEM_PACKAGES' ~/.bashrc 2>/dev/null || """
            r"""echo 'export PIP_BREAK_SYSTEM_PACKAGES=1' >> ~/.bashrc""",
            # Upgrade pip itself now that ignore-installed is set
            "PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install --ignore-installed pip",
        ]
        steps.append(SetupStep(
            name="Python 3 + pip",
            commands=python_cmds,
            verify_command="python3 --version",
            verify_pattern="python 3",
        ))

        # ── 6. Java (OpenJDK) ──
        _java_pkg = cfg.java_package_tpl.format(ver=_java)
        steps.append(SetupStep(
            name=f"Java {_java} (OpenJDK)",
            commands=[
                _pkg_install(_java_pkg),
                # Set JAVA_HOME in profile
                f"""grep -q 'JAVA_HOME.*java-{_java}' ~/.bashrc 2>/dev/null || echo 'export JAVA_HOME={_java_home}
export PATH=$JAVA_HOME/bin:$PATH' >> ~/.bashrc""",
            ],
            verify_command=f"{_java_home}/bin/java --version 2>&1 || java --version 2>&1",
            verify_pattern=f"openjdk {_java}",
        ))

        # ── 7. Maven ──
        steps.append(SetupStep(
            name="Maven installation & configuration",
            commands=[
                _pkg_install(cfg.maven_package),
                "mkdir -p ~/.m2",
                f"cat << 'MVNEOF' > ~/.m2/settings.xml\n{MAVEN_SETTINGS_XML}\nMVNEOF",
            ],
            verify_command="mvn -version",
            verify_pattern="apache maven",
        ))

        # ── 8–11: Binary downloads (parallel) ──────────────────────
        # These steps only fetch pre-built binaries via curl / wget.
        # They don't use the package manager and don't depend on each
        # other, so they share parallel_group="tool_downloads" and
        # execute concurrently.

        # ── 8. Go ──
        steps.append(SetupStep(
            name=f"Go {_go_major}",
            commands=[
                f"curl -fsSL https://go.dev/dl/go{_go}.linux-amd64.tar.gz -o /tmp/go.tar.gz",
                "sudo rm -rf /usr/local/go && sudo tar -C /usr/local -xzf /tmp/go.tar.gz",
                "rm -f /tmp/go.tar.gz",
                r"""grep -q '/usr/local/go/bin' ~/.bashrc 2>/dev/null || echo 'export PATH=$PATH:/usr/local/go/bin
export GOPATH=$HOME/go
export PATH=$PATH:$GOPATH/bin' >> ~/.bashrc""",
            ],
            verify_command="/usr/local/go/bin/go version",
            verify_pattern=f"go{_go_major}",
            parallel_group=PG,
        ))

        # ── 9. Node.js (via nvm) ──
        _ca_bundle = cfg.ca_bundle_path
        steps.append(SetupStep(
            name="Node.js (via nvm)",
            commands=[
                # Install nvm
                f"curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v{_nvm}/install.sh | bash",
                # Install Node LTS and configure NPM
                'bash -l -c "source ~/.nvm/nvm.sh && nvm install --lts"',
                'bash -l -c "source ~/.nvm/nvm.sh && npm config set registry https://artifacts.dell.com/artifactory/api/npm/npm || true"',
                f'bash -l -c "source ~/.nvm/nvm.sh && npm config set cafile {_ca_bundle} || true"',
            ],
            verify_command='bash -l -c "source ~/.nvm/nvm.sh && node --version"',
            verify_pattern="v",
            parallel_group=PG,
        ))

        # ── 10. kubectl ──
        steps.append(SetupStep(
            name="kubectl",
            commands=[
                f"curl -fsSL https://dl.k8s.io/release/v{_kubectl}/bin/linux/amd64/kubectl -o /tmp/kubectl",
                "sudo install -o root -g root -m 0755 /tmp/kubectl /usr/local/bin/kubectl",
                "rm -f /tmp/kubectl",
            ],
            verify_command="kubectl version --client 2>&1 || true",
            verify_pattern="client version",
            parallel_group=PG,
        ))

        # ── 11. Kafka CLI tools (optional) ──
        _kafka_dir = f"kafka_{_kscala}-{_kafka}"
        steps.append(SetupStep(
            name="Kafka CLI tools",
            commands=[
                "mkdir -p ~/tools",
                f"wget -q -c https://archive.apache.org/dist/kafka/{_kafka}/{_kafka_dir}.tgz -O /tmp/kafka.tgz || true",
                "tar -xzf /tmp/kafka.tgz --directory ~/tools 2>/dev/null || true",
                "rm -f /tmp/kafka.tgz",
                f"grep -q '{_kafka_dir}' ~/.bashrc 2>/dev/null || echo 'export PATH=$PATH:~/tools/{_kafka_dir}/bin' >> ~/.bashrc",
            ],
            optional=True,
            parallel_group=PG,
        ))

        # ── 12. Clone repo & verify with make targets ──
        if self.verify_repo and self.repo_url:
            # Derive repo directory name from URL
            # e.g. "auto-onboarding-service-dtmi" from the .git URL
            repo_name = self.repo_url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
            repo_dir = f"~/sourcecode/{repo_name}"

            # Build the clone URL with embedded credentials if available
            if self.git_username and self.git_token:
                # https://user:token@host/path.git
                clone_url = self.repo_url.replace(
                    "https://",
                    f"https://{self.git_username}:{self.git_token}@",
                )
            else:
                clone_url = self.repo_url

            steps.append(SetupStep(
                name=f"Clone repo ({repo_name})",
                commands=[
                    "mkdir -p ~/sourcecode",
                    # Re-use existing clone (git pull) or fresh clone
                    f"if [ -d {repo_dir}/.git ]; then cd {repo_dir} && git pull; "
                    f"else rm -rf {repo_dir} && git clone {clone_url} {repo_dir}; fi",
                ],
                verify_command=f"ls {repo_dir}/Makefile",
                verify_pattern="Makefile",
            ))

            # ── Write ~/make_env.sh helper script ──
            # Instead of inlining dozens of exports into every
            # ``bash -l -c '...'`` command (which causes quoting
            # nightmares, unreadable logs, and potential arg-length
            # issues), we write a small helper script once and
            # ``source`` it before each make target.
            _env_lines = [
                "#!/bin/bash",
                "# Auto-generated by vm_setup.py — environment for make targets.",
                "source ~/.bashrc 2>/dev/null || true",
                f"export PATH=$PATH:/usr/local/go/bin:$HOME/go/bin",
                f"export JAVA_HOME={_java_home}",
                "export PATH=$JAVA_HOME/bin:$PATH",
                "source ~/.nvm/nvm.sh 2>/dev/null || true",
                "export PIP_BREAK_SYSTEM_PACKAGES=1",
                "export GIT_TERMINAL_PROMPT=0",
                # Only enable BuildKit if docker-buildx is installed;
                # otherwise fall back to the legacy builder.
                'if docker buildx version > /dev/null 2>&1; then export DOCKER_BUILDKIT=1; else export DOCKER_BUILDKIT=0; fi',
                "export COMPOSE_INTERACTIVE_NO_CLI=1",
                "export COMPOSE_HTTP_TIMEOUT=300",
                "export COMPOSE_PROGRESS=plain",
                "export DOCKER_CLI_HINTS=false",
            ]
            if self.git_username and self.git_token:
                _env_lines += [
                    f'export GIT_USERNAME="{self.git_username}"',
                    f'export GIT_TOKEN="{self.git_token}"',
                    # GIT_ASKPASS — git calls this script instead of
                    # prompting the user.  Prevents all interactive
                    # password prompts on the host side.
                    'export GIT_ASKPASS="$HOME/git-askpass.sh"',
                    'export GONOSUMCHECK="eos2git.cec.lab.emc.com/*"',
                    'export GONOSUMDB="eos2git.cec.lab.emc.com/*"',
                    'export GOPRIVATE="eos2git.cec.lab.emc.com/*"',
                    # URL rewriting so any git clone of eos2git uses
                    # embedded credentials (works for go mod too).
                    f'git config --global url."https://{self.git_username}:{self.git_token}@eos2git.cec.lab.emc.com/".insteadOf "https://eos2git.cec.lab.emc.com/" 2>/dev/null || true',
                ]
            _env_b64 = base64.b64encode(
                ("\n".join(_env_lines) + "\n").encode()
            ).decode()

            steps.append(SetupStep(
                name="Write make-environment helper (~/make_env.sh)",
                commands=[
                    f"echo '{_env_b64}' | base64 -d > ~/make_env.sh && chmod +x ~/make_env.sh",
                    "cat ~/make_env.sh",  # show it in the log for debugging
                ],
            ))

            # Short prefix sourced before each make target — keeps
            # commands readable in logs and avoids all quoting issues.
            _src = f"source ~/make_env.sh && cd {repo_dir}"

            steps.append(SetupStep(
                name="Verify: make compile-local",
                commands=[
                    f"bash -l -c '{_src} && make compile-local'",
                ],
                max_retries=1,
            ))

            steps.append(SetupStep(
                name="Verify: make unit-test-local",
                commands=[
                    f"bash -l -c '{_src} && make unit-test-local'",
                ],
                max_retries=1,
            ))

            # ── Docker network reset ──
            # Stale iptables rules / bridge networks from previous
            # docker-compose runs cause "failed to set up container
            # networking: driver failed programming external
            # connectivity".  The only reliable fix is to nuke all
            # Docker state and restart the daemon.
            _docker_reset_cmds = [
                # Stop and remove ALL containers
                f"bash -l -c '{_src} && docker compose down --remove-orphans --volumes 2>/dev/null || true'",
                "docker ps -aq | xargs -r docker rm -f 2>/dev/null || true",
                # Prune networks, volumes, dangling images
                "docker network prune -f 2>/dev/null || true",
                "docker volume prune -f 2>/dev/null || true",
                # Flush Docker iptables chains to fix stale rules
                "sudo iptables -t nat -F DOCKER 2>/dev/null || true",
                "sudo iptables -t nat -F DOCKER-INGRESS 2>/dev/null || true",
                "sudo iptables -t filter -F DOCKER 2>/dev/null || true",
                "sudo iptables -t filter -F DOCKER-ISOLATION-STAGE-1 2>/dev/null || true",
                "sudo iptables -t filter -F DOCKER-ISOLATION-STAGE-2 2>/dev/null || true",
                # Restart Docker daemon — recreates bridge + iptables
                "sudo systemctl restart docker",
                # Wait for Docker to be ready
                "sleep 3 && docker info > /dev/null 2>&1",
            ]

            steps.append(SetupStep(
                name="Docker network reset (pre docker-build)",
                commands=_docker_reset_cmds,
                optional=True,
            ))

            steps.append(SetupStep(
                name="Verify: make docker-build",
                commands=[
                    f"bash -l -c '{_src} && make docker-build'",
                ],
                max_retries=2,
                timeout=self.DEFAULT_DOCKER_BUILD_TIMEOUT,
            ))

            # Same Docker reset before component-test — docker-build
            # may have left containers / networks in a broken state.
            steps.append(SetupStep(
                name="Docker network reset (pre component-test)",
                commands=_docker_reset_cmds,
                optional=True,
            ))

            # The actual component-test.  On failure the wrapper
            # captures docker-compose logs (last 200 lines per service)
            # before exiting so the SSH output includes diagnostic info.
            _ct_fail_handler = (
                "echo === COMPONENT-TEST FAILED ===; "
                "docker compose logs --tail=200 2>/dev/null; "
                "echo === END docker-compose logs ===; "
                "docker compose ps -a 2>/dev/null; "
                "exit 1"
            )
            steps.append(SetupStep(
                name="Verify: make component-test",
                commands=[
                    f"bash -l -c '{_src} && make component-test || {{ {_ct_fail_handler}; }}'",
                ],
                max_retries=2,
                timeout=self.DEFAULT_LONG_TIMEOUT,
            ))

        return steps

    # ── Utility: print environment summary ──────────────────────────

    async def print_environment_summary(self):
        """Print a summary of installed software versions."""
        print("\n  =============================================")
        print("  Installed Software Versions")
        print(f"  OS: {self.os_config.label}")
        print("  =============================================")

        cfg = self.os_config
        _java_home = cfg.java_home_tpl.format(ver=self.java_version)
        checks = [
            ("OS", "cat /etc/os-release 2>&1 | grep PRETTY_NAME | cut -d= -f2 | tr -d '\"'"),
            ("Python", "python3 --version 2>&1"),
            ("Java", f"{_java_home}/bin/java --version 2>&1 | head -1 || java --version 2>&1 | head -1"),
            ("Maven", "mvn -version 2>&1 | head -1"),
            ("Go", "/usr/local/go/bin/go version 2>&1"),
            ("Docker", "docker --version 2>&1"),
            ("Compose", "docker compose version 2>&1"),
            ("Node.js", 'bash -l -c "source ~/.nvm/nvm.sh 2>/dev/null && node --version 2>&1"'),
            ("npm", 'bash -l -c "source ~/.nvm/nvm.sh 2>/dev/null && npm --version 2>&1"'),
            ("Git", "git --version 2>&1"),
            ("kubectl", "kubectl version --client --short 2>&1 || kubectl version --client 2>&1 | head -1"),
            ("pip", "pip3 --version 2>&1 | head -1"),
        ]

        for name, cmd in checks:
            rc, out, _ = await self.ssh.run(cmd, timeout=15)
            version = out.strip().split("\n")[0][:80] if out.strip() else "not found"
            print(f"  {name:12s}: {version}")

        print()
