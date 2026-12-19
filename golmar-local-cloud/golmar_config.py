"""Shared configuration and TLS preparation for the add-on and Docker.

Home Assistant owns /data/options.json. An optional, user-editable JSON file
overrides those options, and environment variables take precedence over both.
The optional Supervisor options snapshot may contain device credentials.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def read_options(path):
    """Read an optional JSON object, reporting errors without its contents."""
    if not path:
        return {}
    path = Path(path)
    try:
        with path.open(encoding="utf-8-sig") as handle:
            value = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read JSON configuration at {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Configuration at {path} must be a JSON object")
    return value


def load_options():
    """Load Supervisor options, then the optional user configuration."""
    data = Path(os.environ.get("SUPERVISOR_DATA_DIR", os.environ.get("DATA_DIR", "/data")))
    options = read_options(data / "options.json")
    options.update(read_options(os.environ.get("GOLMAR_CONFIG_FILE")))
    return options


def option(options, key, default=None):
    """Read an option, accepting explicit true/false environment values."""
    value = os.environ.get(key.upper(), options.get(key, default))
    if isinstance(default, bool) and isinstance(value, str):
        if value.lower() in ("true", "1", "yes", "on"):
            return True
        if value.lower() in ("false", "0", "no", "off"):
            return False
        raise ValueError(f"Invalid boolean option: {key}")
    return value


def create_config():
    """Create an empty override file once, without overwriting user data."""
    path = os.environ.get("GOLMAR_CONFIG_FILE")
    if not path:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write("{}\n")


def migrate_data():
    """Copy legacy application data to the user-accessible folder once."""
    source_name = os.environ.get("GOLMAR_LEGACY_DATA_DIR")
    if not source_name:
        return
    source = Path(source_name)
    target = Path(os.environ.get("DATA_DIR", "/data"))
    if source.resolve() == target.resolve():
        return
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = target / ".migrated-from-addon-data"
    if marker.exists():
        return
    if source.exists():
        # Supervisor owns options.json. TLS is migrated separately to /ssl.
        excluded = {"options.json", "cert.pem", "key.pem"}

        def copy_entry(src, dst):
            if src.is_symlink():
                raise ValueError(f"Refusing to migrate a symbolic link: {src}")
            if src.is_dir():
                dst.mkdir(mode=0o700, parents=True, exist_ok=True)
                for child in src.iterdir():
                    copy_entry(child, dst / child.name)
            elif src.is_file() and not dst.exists():
                # Publish complete files only. A failed copy can be retried.
                fd, name = tempfile.mkstemp(dir=dst.parent)
                try:
                    with os.fdopen(fd, "wb") as out, src.open("rb") as inp:
                        shutil.copyfileobj(inp, out)
                    os.replace(name, dst)
                finally:
                    Path(name).unlink(missing_ok=True)

        for entry in source.iterdir():
            if entry.name not in excluded:
                copy_entry(entry, target / entry.name)
    marker.touch(mode=0o600)
    print(f"Application data ready at {target}", flush=True)


def export_supervisor_options():
    """Publish a private snapshot for inspection in HA's app folder."""
    supervisor = os.environ.get("SUPERVISOR_DATA_DIR")
    if not supervisor:
        return
    target = Path(os.environ.get("DATA_DIR", "/data")) / "supervisor-options.json"
    options = read_options(Path(supervisor) / "options.json")
    fd, name = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(options, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.chmod(name, 0o600)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def _openssl(*args):
    try:
        return subprocess.run(
            ["openssl", *map(str, args)], check=True, capture_output=True
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        reason = detail[-1] if detail else f"exit status {exc.returncode}"
        raise ValueError(f"OpenSSL {args[0]} failed: {reason}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot run OpenSSL: {exc}") from exc


def _validate_pair(cert, key):
    public_cert = _openssl("x509", "-in", cert, "-pubkey", "-noout")
    public_key = _openssl("pkey", "-in", key, "-passin", "pass:", "-pubout")
    if public_cert != public_key:
        raise ValueError(f"TLS certificate and key do not match: {cert}, {key}")


def _copy_pair(source_cert, source_key, cert, key):
    """Copy a validated pair without replacing any existing destination."""
    created = []
    try:
        for source, target, mode in ((source_cert, cert, 0o644), (source_key, key, 0o600)):
            target.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
            created.append(target)
            with os.fdopen(fd, "wb") as out, source.open("rb") as inp:
                shutil.copyfileobj(inp, out)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def _is_legacy_generated_cert(cert, discovery_host, broker_host):
    """Recognize the old add-on's self-signed CA certificate conservatively."""
    details = _openssl("x509", "-in", cert, "-noout", "-subject", "-issuer",
                       "-nameopt", "RFC2253", "-ext",
                       "basicConstraints,subjectAltName").decode("utf-8", "replace")
    lines = details.splitlines()
    subject = next((line.split("=", 1)[1].strip() for line in lines
                    if line.startswith("subject=")), "")
    issuer = next((line.split("=", 1)[1].strip() for line in lines
                   if line.startswith("issuer=")), "")
    names = set(re.findall(r"DNS:([^,\s]+)", details))
    expected = {discovery_host, broker_host, "*.qvcloud.net",
                "*.amazonaws.com", "*.aliyuncs.com"}
    return (subject == issuer == f"CN={discovery_host}"
            and "CA:TRUE" in details and names == expected)


def _backup_tls_pair(cert, key):
    """Keep the original pair before replacing a generated certificate."""
    fingerprint = hashlib.sha256(cert.read_bytes()).hexdigest()[:16]
    backup_cert = cert.with_name(f"{cert.name}.legacy-{fingerprint}.bak")
    backup_key = key.with_name(f"{key.name}.legacy-{fingerprint}.bak")
    if backup_cert.exists() or backup_key.exists():
        if (not backup_cert.exists() or not backup_key.exists()
                or backup_cert.read_bytes() != cert.read_bytes()
                or backup_key.read_bytes() != key.read_bytes()):
            raise ValueError("Existing TLS backup does not match the active pair")
    else:
        _copy_pair(cert, key, backup_cert, backup_key)
    return backup_cert, backup_key


def _replace_file(source, target, mode):
    """Replace one file atomically using a temporary file in its directory."""
    fd, name = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as out, source.open("rb") as inp:
            shutil.copyfileobj(inp, out)
        os.chmod(name, mode)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def _generate_tls_pair(cert, key, discovery_host, broker_host):
    """Generate a server leaf with explicit X.509 extensions."""
    with tempfile.TemporaryDirectory() as tmp:
        temp_cert, temp_key = Path(tmp) / "cert.pem", Path(tmp) / "key.pem"
        sans = (f"subjectAltName=DNS:{discovery_host},DNS:{broker_host},"
                "DNS:*.qvcloud.net,DNS:*.amazonaws.com,DNS:*.aliyuncs.com")
        _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", temp_key,
                 "-out", temp_cert, "-days", "3650", "-subj", f"/CN={discovery_host}",
                 "-addext", sans, "-addext", "basicConstraints=critical,CA:FALSE",
                 "-addext", "keyUsage=critical,digitalSignature,keyEncipherment",
                 "-addext", "extendedKeyUsage=serverAuth")
        _validate_pair(temp_cert, temp_key)
        _copy_pair(temp_cert, temp_key, cert, key)


def prepare_tls(discovery_host, broker_host):
    """Keep an existing pair, migrate a legacy pair, or generate a new pair."""
    data = Path(os.environ.get("DATA_DIR", "/data"))
    # A legacy pair is imported only once. Deleting the active pair must allow
    # regeneration instead of silently restoring the old certificate.
    marker = data / ".tls-initialized" if os.environ.get("GOLMAR_LEGACY_DATA_DIR") else None

    def mark_initialized():
        if marker is not None:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch(mode=0o600)

    cert = Path(os.environ.get("TLS_CERT", str(data / "cert.pem")))
    key = Path(os.environ.get("TLS_KEY", str(data / "key.pem")))
    if cert.resolve() == key.resolve():
        raise ValueError("TLS_CERT and TLS_KEY must be different files")
    if cert.exists() != key.exists():
        raise ValueError(f"Incomplete TLS pair at {cert} and {key}; restore both files")
    if cert.exists():
        _validate_pair(cert, key)
        # Only migrate a pair matching the add-on's old generated certificate.
        # User-supplied pairs with other attributes are left untouched.
        if (marker is not None and marker.exists()
                and _is_legacy_generated_cert(cert, discovery_host, broker_host)):
            backup_cert, backup_key = _backup_tls_pair(cert, key)
            # Generate and validate separately before touching the active pair.
            with tempfile.TemporaryDirectory() as tmp:
                new_cert, new_key = Path(tmp) / "cert.pem", Path(tmp) / "key.pem"
                _generate_tls_pair(new_cert, new_key, discovery_host, broker_host)
                _replace_file(new_key, key, 0o600)
                try:
                    _replace_file(new_cert, cert, 0o644)
                except OSError:
                    _replace_file(backup_key, key, 0o600)
                    raise
            print(f"Updated generated TLS pair; backup at {backup_cert} and {backup_key}",
                  flush=True)
        mark_initialized()
        return

    legacy = Path(os.environ.get("GOLMAR_LEGACY_DATA_DIR", str(data)))
    old_cert, old_key = legacy / "cert.pem", legacy / "key.pem"
    if marker is not None and marker.exists():
        pass  # The active pair was removed; generate a fresh one below.
    elif old_cert.exists() != old_key.exists():
        print(f"Incomplete legacy TLS pair at {legacy}; generating a new pair. "
              "Legacy files are retained.", file=sys.stderr, flush=True)
    elif old_cert.exists():
        try:
            _validate_pair(old_cert, old_key)
        except ValueError as exc:
            print(f"Invalid legacy TLS pair at {legacy}: {exc}. Generating a new pair. "
                  "Legacy files are retained.", file=sys.stderr, flush=True)
        else:
            _copy_pair(old_cert, old_key, cert, key)
            mark_initialized()
            print(f"Migrated existing TLS pair to {cert} and {key}", flush=True)
            return

    for host in (discovery_host, broker_host):
        if not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise ValueError("Invalid discovery or broker hostname")
    _generate_tls_pair(cert, key, discovery_host, broker_host)
    mark_initialized()
    print(f"Generated TLS pair at {cert} and {key}", flush=True)


def main(args):
    """Small CLI used by both container entrypoints."""
    if args == ["prepare"]:
        create_config()
        options = load_options()
        migrate_data()
        export_supervisor_options()
        prepare_tls(option(options, "discovery_host", "golmar.qvcloud.net"),
                    option(options, "broker_host", "mqttsr1.qvcloud.net"))
        print(f"Configuration file: {os.environ.get('GOLMAR_CONFIG_FILE', '(none)')}", flush=True)
    elif len(args) == 3 and args[0] == "get":
        try:
            default = json.loads(args[2])
        except ValueError:
            default = args[2]
        value = option(load_options(), args[1], default)
        if isinstance(value, bool):
            print(str(value).lower())
        else:
            print("" if value is None else value)
    else:
        raise ValueError("Usage: golmar_config.py prepare | get KEY DEFAULT")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError) as error:
        print(f"Golmar configuration error: {error}", file=sys.stderr, flush=True)
        sys.exit(1)
