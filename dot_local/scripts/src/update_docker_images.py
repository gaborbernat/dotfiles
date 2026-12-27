# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "rich>=15.0.0",
# ]
# ///
"""Update images pulled from a registry without removing local Docker data."""

import dataclasses
import json
import os
import platform
import pty
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # docker commands are this script's interface
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, NotRequired, TypedDict

from rich import box
from rich.console import Console
from rich.live import Live
from rich.table import Table

if TYPE_CHECKING:
    from collections.abc import Iterator

_CONSOLE: Final = Console()


def main() -> None:
    if registry := scan_images():
        update_registry_images(registry)
    else:
        _CONSOLE.print("No registry-backed images to check.")
    if any(image.state in {"unreachable", "failed", "error"} for image in registry):
        raise SystemExit(1)


def scan_images() -> list[ImageStatus]:
    listing: Final = subprocess.run(
        [
            "docker",
            "images",
            "--digests",
            "--no-trunc",
            "--format",
            "{{.Repository}}:{{.Tag}}\t{{.ID}}\t{{.Digest}}\t{{.Size}}",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if listing.returncode:
        msg = f"docker images failed: {short_error(listing.stderr)}"
        raise RuntimeError(msg)
    rows: Final = [
        parts
        for raw_line in listing.stdout.splitlines()
        if (
            len(parts := raw_line.split("\t")) == 4  # ruff: ignore[magic-value-comparison]  # Docker fields
            and "<none>" not in parts[0]
        )
    ]
    inspected: Final = bulk_inspect([row[1] for row in rows])
    registry: Final[list[ImageStatus]] = []
    for image, image_id, digest, size in rows:
        if (info := inspected.get(image_id)) is None:
            continue
        repo = image.rsplit(":", 1)[0]
        # Containerd can record Identity.Pull for images built locally, so Build takes precedence.
        if (
            not info.locally_built
            and canonical_repo(repo) in info.pulled_from
            and (matched := digests_for_repo(repo, info.repo_digests))
        ):
            registry.append(
                ImageStatus(
                    image=image,
                    local=digest if digest.startswith("sha256:") else "",
                    size=size,
                    created=info.created,
                    platform=info.platform,
                    registry_digests=matched,
                )
            )
    registry.sort(key=lambda status: status.created or datetime.min.replace(tzinfo=UTC), reverse=True)
    return registry


def short_error(text: str) -> str:
    return next((stripped for raw in reversed(text.splitlines()) if (stripped := raw.strip())), "")[:44]


def bulk_inspect(image_ids: list[str]) -> dict[str, InspectedImage]:
    if not image_ids:
        return {}
    # Raw JSON rather than --format: Docker omits Identity for images it has no record for, and a template
    # referencing a missing key aborts the whole batch.
    result: Final = subprocess.run(
        ["docker", "image", "inspect", *sorted(set(image_ids))],
        check=False,
        capture_output=True,
        text=True,
    )
    # An image removed between listing and inspecting only drops out of the batch; Docker still prints the rest.
    if result.returncode and any("No such image" not in line for line in result.stderr.splitlines() if line.strip()):
        msg = f"docker image inspect failed: {short_error(result.stderr)}"
        raise RuntimeError(msg)
    entries: Final[list[DockerInspect]] = json.loads(result.stdout or "[]")
    return {
        entry["Id"]: InspectedImage(
            repo_digests=set(entry.get("RepoDigests") or []),
            created=parse_created(entry.get("Created", "")),
            platform="/".join(
                part for part in (entry.get("Os", ""), entry.get("Architecture", ""), entry.get("Variant", "")) if part
            ),
            pulled_from={pull["Repository"] for pull in (entry.get("Identity") or {}).get("Pull") or []},
            locally_built=bool((entry.get("Identity") or {}).get("Build")),
        )
        for entry in entries
    }


class DockerPull(TypedDict):
    Repository: str


class DockerIdentity(TypedDict):
    Pull: NotRequired[list[DockerPull] | None]
    Build: NotRequired[list[dict[str, str]] | None]


class DockerInspect(TypedDict):
    Id: str
    RepoDigests: NotRequired[list[str] | None]
    Created: NotRequired[str]
    Os: NotRequired[str]
    Architecture: NotRequired[str]
    Variant: NotRequired[str]
    Identity: NotRequired[DockerIdentity | None]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class InspectedImage:
    repo_digests: set[str]
    created: datetime | None
    platform: str
    pulled_from: set[str]
    locally_built: bool


def parse_created(value: str) -> datetime | None:
    if not (text := value.strip()):
        return None
    try:
        return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text.replace("Z", "+00:00")))
    except ValueError:
        return None


def canonical_repo(repo: str) -> str:
    if has_registry_host(repo):
        return repo
    return f"docker.io/{repo}" if "/" in repo else f"docker.io/library/{repo}"


def has_registry_host(repo: str) -> bool:
    host, slash, _ = repo.partition("/")
    return bool(slash) and (host == "localhost" or "." in host or ":" in host)


def digests_for_repo(repo: str, entries: set[str]) -> set[str]:
    return {digest for name, _, digest in (entry.partition("@") for entry in entries) if name == repo and digest}


# Mutable because worker threads update the progress fields under the shared lock.
@dataclasses.dataclass(slots=True, kw_only=True)
class ImageStatus:
    image: str
    local: str
    size: str
    created: datetime | None
    platform: str
    registry_digests: set[str]
    state: str = "checking"
    detail: str = ""
    duration: float | None = None


def update_registry_images(images: list[ImageStatus]) -> None:
    lock: Final = threading.Lock()
    with (
        Live(render(images, lock), console=_CONSOLE, refresh_per_second=12, transient=True) as live,
        ThreadPoolExecutor() as executor,
    ):
        futures = {executor.submit(process_image, status, lock): status for status in images}
        while any(not future.done() for future in futures):
            live.update(render(images, lock))
            time.sleep(0.1)
    # Surface worker exceptions instead of leaving the image stuck at "checking" with no error.
    for future, status in futures.items():
        try:
            future.result()
        except Exception as exc:  # ruff: ignore[catch-exception-or-base-exception]  # report per-image failure
            with lock:
                status.state = "error"
                status.detail = str(exc)
    _CONSOLE.print(render(images, lock))


def render(images: list[ImageStatus], lock: threading.Lock) -> Table:
    table: Final = Table(title="Docker Image Update Summary", box=box.SIMPLE_HEAVY)
    table.add_column("#", justify="right")
    table.add_column("Image", style="bold")
    table.add_column("Platform")
    table.add_column("Status")
    table.add_column("Updated", justify="right")
    table.add_column("Size", justify="right")
    table.add_column("Time", justify="right")
    with lock:
        rows = [(s.image, s.platform, s.state, s.detail, s.created, s.size, s.duration) for s in images]
    state_style: Final = {
        "checking": "dim",
        "pulling": "yellow",
        "up to date": "blue",
        "updated": "green",
        "unreachable": "yellow",
        "local only": "dim",
        "failed": "red",
        "error": "red",
    }
    for index, (image, image_platform, state, detail, created, size, duration) in enumerate(rows, 1):
        table.add_row(
            str(index),
            image,
            render_platform(image_platform),
            f"[{state_style.get(state, '')}]{state}{f' [dim]({detail})[/dim]' if detail else ''}[/]",
            format_age(created),
            size,
            format_duration(duration),
        )
    return table


def render_platform(image_platform: str) -> str:
    # Flag a mismatch (e.g. an amd64 image pulled onto an arm64 host) so emulated images stand out.
    arch: Final = image_platform.split("/")[1] if "/" in image_platform else ""
    machine: Final = platform.machine()
    if arch and arch != {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine):
        return f"[yellow]{image_platform}[/]"
    return image_platform


def format_age(created: datetime | None) -> str:
    if created is None:
        return ""
    days: Final = (datetime.now(UTC) - created).days
    days_per_week: Final = 7
    days_per_month: Final = 30
    days_per_year: Final = 365
    if days < 1:
        return "today"
    if days < days_per_week:
        return f"{days}d ago"
    if days < days_per_month:
        return f"{days // days_per_week}w ago"
    if days < days_per_year:
        return f"{days // days_per_month}mo ago"
    return f"{days // days_per_year}y ago"


def format_duration(duration: float | None) -> str:
    if duration is None:
        return ""
    seconds_per_minute: Final = 60
    if duration < seconds_per_minute:
        return f"{duration:.1f}s"
    return f"{int(duration // seconds_per_minute)}m{int(duration % seconds_per_minute)}s"


def process_image(status: ImageStatus, lock: threading.Lock) -> None:
    started: Final = time.monotonic()
    remote, reason = registry_digest(status, lock)
    if reason == _NOT_ON_REGISTRY:
        finish(status, lock, "local only", started, reason)
        return
    if remote is None:
        finish(status, lock, "unreachable", started, reason)
        return
    if remote == status.local or remote in status.registry_digests:
        finish(status, lock, "up to date", started)
        return
    with lock:
        status.state = "pulling"
    ok, error, downloaded = docker_pull(status.image, status, lock)
    if not ok:
        finish(status, lock, "failed", started, error)
        return
    finish(
        status, lock, "updated", started, update_detail(status.local, remote, downloaded, time.monotonic() - started)
    )


# Docker Hub throttles its token endpoint per account, so a handful of concurrent lookups finishes sooner than
# dozens that keep getting refused.
_REGISTRY_SLOTS: Final = threading.Semaphore(4)
_NOT_ON_REGISTRY: Final = "not on registry"


def registry_digest(status: ImageStatus, lock: threading.Lock) -> tuple[str | None, str]:
    # A single-platform image of another architecture (i386/alpine on an amd64 host) only resolves for its own
    # platform; the lookup would otherwise ask for the host's.
    os_name, arch, *variant = status.platform.split("/")
    if shutil.which("crane"):
        command = ["crane", "digest", "--platform", status.platform, status.image]
    elif shutil.which("skopeo"):
        command = [
            "skopeo",
            "inspect",
            "--no-tags",
            "--override-os",
            os_name,
            "--override-arch",
            arch,
            *(["--override-variant", variant[0]] if variant else []),
            "--format",
            "{{.Digest}}",
            f"docker://{status.image}",
        ]
    else:
        return None, "crane or skopeo not installed"
    delays: Final = backoff_delays()
    attempt = 0
    while True:
        with _REGISTRY_SLOTS:
            result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode == 0 or not (rate_limited(result.stderr) or auth_throttled(result.stderr, attempt)):
            break
        attempt += 1
        wait_out_rate_limit(status, lock, "checking", next(delays))
    if result.returncode == 0 and (digest := result.stdout.strip()):
        if canonical_repo(status.image.rsplit(":", 1)[0]).startswith("docker.io/"):
            _LOGIN_WORKED.set()
        return digest, ""
    # Signed in, Docker Hub answers "denied" for a repository that does not exist, such as a local build Docker
    # recorded as pulled; there is nothing to update.
    if "requested access to the resource is denied" in result.stderr.lower():
        return None, _NOT_ON_REGISTRY
    if any(token in result.stderr.lower() for token in ("unauthorized", "401", "denied", "403", "forbidden")):
        return None, "auth required"
    # skopeo nests the cause at the end ("parsing image name ...: fetching manifest ...: <cause>").
    return None, short_error(result.stderr.rsplit(": ", 1)[-1])


def finish(status: ImageStatus, lock: threading.Lock, state: str, started: float, detail: str = "") -> None:
    with lock:
        status.state = state
        status.detail = detail
        status.duration = time.monotonic() - started


def rate_limited(output: str) -> bool:
    lowered: Final = output.lower()
    return any(token in lowered for token in ("toomanyrequests", "too many requests", "429"))


# Under parallel load Docker Hub's token endpoint rejects valid credentials, so a few retries tell throttling apart
# from a wrong login.
_AUTH_RETRIES: Final = 8


# Set once any lookup gets a token: the login is then known good, so later token refusals are throttling however long
# they last.
_LOGIN_WORKED: Final = threading.Event()


def auth_throttled(output: str, attempt: int) -> bool:
    return (_LOGIN_WORKED.is_set() or attempt < _AUTH_RETRIES) and "unable to retrieve auth token" in output.lower()


# Docker Hub refills its pull quota gradually, so waiting and retrying finishes every image instead of failing the
# ones that hit the limit.
def backoff_delays() -> Iterator[float]:
    delay = 5.0
    while True:
        yield delay
        delay = min(delay * 2, 300.0)


def wait_out_rate_limit(status: ImageStatus, lock: threading.Lock, state: str, delay: float) -> None:
    with lock:
        status.state = state
        status.detail = f"rate limited, retrying in {delay:.0f}s"
    time.sleep(delay)
    with lock:
        status.detail = ""


def docker_pull(image: str, status: ImageStatus, lock: threading.Lock) -> tuple[bool, str, int]:
    delays: Final = backoff_delays()
    attempt = 0
    while not (pulled := docker_pull_once(image))[0] and (
        rate_limited(pulled[1]) or auth_throttled(pulled[1], attempt)
    ):
        attempt += 1
        wait_out_rate_limit(status, lock, "pulling", next(delays))
    ok, output, downloaded = pulled
    return ok, "" if ok else short_error(output), downloaded


def docker_pull_once(image: str) -> tuple[bool, str, int]:
    # A pty makes docker emit per-layer progress ("Downloading [..] done/total"); summing each layer's total yields
    # the downloaded bytes, which the non-tty capture_output never prints.
    download: Final = re.compile(r"([0-9a-f]{6,}): Downloading\s+\[[^\]]*\]\s+[0-9.]+[A-Za-z]+/([0-9.]+[A-Za-z]+)")
    layer_totals: Final[dict[str, int]] = {}
    output: Final[list[str]] = []
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execvp("docker", ["docker", "pull", image])
        except OSError:
            os._exit(127)
    try:
        while True:
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            text = data.decode("utf-8", "replace")
            output.append(text)
            for layer, total in download.findall(text):
                layer_totals[layer] = parse_size(total)
    finally:
        os.close(fd)
    if os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0:
        return True, "", sum(layer_totals.values())
    return False, "".join(output), 0


def parse_size(text: str) -> int:
    if match := re.match(r"\s*([0-9.]+)\s*([A-Za-z]+)", text):
        units: Final = {"b": 1, "kb": 1000, "mb": 1000**2, "gb": 1000**3, "tb": 1000**4}
        return int(float(match.group(1)) * units.get(match.group(2).lower(), 1))
    return 0


def update_detail(old: str, new: str, downloaded: int, duration: float) -> str:
    move: Final = f"{short_digest(old)} → {short_digest(new)}"
    if downloaded and duration:
        return f"{move} · {format_bytes(downloaded)} @ {format_bytes(downloaded / duration)}/s"
    return move


def short_digest(digest: str) -> str:
    return digest.removeprefix("sha256:")[:12] if digest else "?"


def format_bytes(num: float) -> str:
    decimal_unit: Final = 1000
    for unit in ("B", "KB", "MB", "GB"):
        if num < decimal_unit:
            return f"{num:.0f}{unit}" if unit == "B" else f"{num:.1f}{unit}"
        num /= decimal_unit
    return f"{num:.1f}TB"


if __name__ == "__main__":
    main()
