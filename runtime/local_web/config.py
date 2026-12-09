"""Read the current user's SmartKit web settings without changing host access."""
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv6Address
import os
from pathlib import Path
import re
import stat
import sys
from typing import Optional, Tuple
from urllib.parse import urlsplit

from project_state.structured import StructuredConfigError, parse_document

from . import HOST, PORT as DEFAULT_PORT, storage


@dataclass(frozen=True)
class LocalWebConfig:
    path: Path
    port: int
    origin: str
    base_url: str
    preview_roots: Tuple[Path, ...] = ()
    proxy_token: bytes = field(default=b"", repr=False)
    owner_login_socket: Optional[Path] = None

    @property
    def link_base_url(self) -> str:
        return self.base_url if self.proxy_token else self.origin

    @property
    def proxy_origin(self) -> str:
        url = urlsplit(self.base_url)
        authority = url.netloc[:-4] if url.port == 443 else url.netloc
        return f"https://{authority}"


def loopback_origin(port: int) -> str:
    # Browsers omit the default HTTP port when serializing Origin.
    return f"http://{HOST}" if port == 80 else f"http://{HOST}:{port}"


def _normalize_base_url(value: object) -> Optional[str]:
    # URL parsers may discard whitespace or reinterpret a backslash in a browser.
    if not isinstance(value, str) or re.search(r"[^\x21-\x7e]|[\\?#]", value):
        return None
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        return None
    authority = re.fullmatch(r"(\[[A-Fa-f0-9:.]+\]|[A-Za-z0-9.-]+)(?::[0-9]+)?", url.netloc)
    if url.scheme not in ("http", "https") or not authority or port == 0:
        return None
    host = authority[1].lower()
    if host.startswith("["):
        try:
            IPv6Address(host[1:-1])
        except ValueError:
            return None
    else:
        domain = host[:-1] if host.endswith(".") else host
        labels = domain.split(".")
        if len(domain) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
        ):
            return None
        # Browsers treat a numeric final label as IPv4 and accept noncanonical spellings.
        if re.fullmatch(r"[0-9]+|0x[0-9a-f]*", labels[-1]):
            try:
                if str(IPv4Address(host)) != host:
                    return None
            except ValueError:
                return None
    # Keep a reverse proxy's prefix stable across browser and server decoding.
    if not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)*/?", url.path) or any(
        segment in (".", "..") for segment in url.path.split("/")
    ):
        return None
    netloc = host if port is None else f"{host}:{port}"
    return f"{url.scheme}://{netloc}{url.path.rstrip('/')}"


def _proxy_token(path: Path) -> bytes:
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077):
                raise ValueError("local_web.proxy_token_file must be a private file owned by the service user")
            token = stream.read(66)
    except OSError:
        raise ValueError("Cannot read local_web.proxy_token_file") from None
    if re.fullmatch(rb"[0-9a-f]{64}\n?", token) is None:
        raise ValueError("local_web.proxy_token_file must contain a 64-character lowercase hexadecimal token")
    return token.rstrip(b"\n")


def load() -> LocalWebConfig:
    """Load one settings snapshot. Use defaults only for absent data."""
    if sys.platform == "win32":
        directory = storage._windows_local_appdata()
    else:
        configured = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        directory = configured if configured.is_absolute() else Path.home() / ".config"
    path = directory / "smartkit" / "config.toml"
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        content = b""
    try:
        document = parse_document(content, "toml")
    except (StructuredConfigError, UnicodeDecodeError):
        # Parser errors may contain values from the configuration file.
        raise ValueError(f"Invalid TOML in {path}: check the UTF-8 configuration syntax") from None

    web = document.get("local_web", {})
    if not isinstance(web, dict):
        raise ValueError(f"Expected a [local_web] table in {path}")
    port = web.get("port", DEFAULT_PORT)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError(f"Expected local_web.port in {path} to be an integer from 1 to 65535")
    origin = loopback_origin(port)
    base_url = _normalize_base_url(web["base_url"]) if "base_url" in web else origin
    if base_url is None:
        raise ValueError(
            f"Invalid local_web.base_url in {path}: use an absolute HTTP(S) URL with a valid host, "
            "optional port and plain path prefix, and no credentials, query, or fragment"
        )
    roots = web.get("preview_roots", [])
    if not isinstance(roots, list) or any(
        not isinstance(value, str) or not Path(value).is_absolute() or "\x00" in value
        or Path(value).parent == Path(value) or ".." in Path(value).parts for value in roots
    ):
        raise ValueError("local_web.preview_roots must list absolute, non-root directories")
    preview_roots = tuple(sorted({Path(value) for value in roots}, key=lambda root: (-len(root.parts), str(root))))
    token = b""
    if "proxy_token_file" in web:
        token_path = web["proxy_token_file"]
        if (not sys.platform.startswith("linux") or urlsplit(base_url).scheme != "https"
                or not isinstance(token_path, str) or not Path(token_path).is_absolute() or "\x00" in token_path):
            raise ValueError("local_web.proxy_token_file requires Linux, an HTTPS base_url, and an absolute file path")
        token = _proxy_token(Path(token_path))
    login_socket = None
    if "owner_login_socket" in web:
        value = web["owner_login_socket"]
        if (not token or not isinstance(value, str) or not Path(value).is_absolute()
                or ".." in Path(value).parts or "\x00" in value):
            raise ValueError("local_web.owner_login_socket needs an absolute Unix socket path and proxy_token_file")
        login_socket = Path(value)
    return LocalWebConfig(path, port, origin, base_url, preview_roots, token, login_socket)
