#!/usr/bin/env python3
"""Apply the pinned macOS GPUI fix and build/run hwtools reproducibly."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
EXPECTED_REV = "474dcb1d85d34c30aceef1900b24e4d27665eee8"
TOOLCHAIN_ENV = os.environ.copy()
TOOLCHAIN_ENV.setdefault("RUSTUP_TOOLCHAIN", "stable")
OLD = "                    let session: *mut AnyObject =\n                        msg_send![app, beginModalSessionForWindow: native_window];"
NEW = "                    let session: objc2_app_kit::NSModalSession =\n                        msg_send![app, beginModalSessionForWindow: native_window];"
REPLACEMENTS = (
    (
        "fn end_modal_session(session: *mut AnyObject) {",
        "fn end_modal_session(session: objc2_app_kit::NSModalSession) {",
    ),
    ("            let session = address as *mut AnyObject;", "            let session = address as objc2_app_kit::NSModalSession;"),
    ("    modal_session: Option<*mut AnyObject>,", "    modal_session: Option<objc2_app_kit::NSModalSession>,"),
)


def command(*args: str, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        env=TOOLCHAIN_ENV,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )


def patch_pinned_gpui() -> Path:
    cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    candidates = list(cargo_home.glob(f"git/checkouts/zed-*/{EXPECTED_REV[:7]}/crates/gpui_macos"))
    if len(candidates) != 1:
        raise SystemExit(
            f"expected one checkout of pinned GPUI {EXPECTED_REV[:7]}, found {len(candidates)}; "
            "run cargo fetch first"
        )
    crate = candidates[0]
    manifest = (crate / "Cargo.toml").read_text()
    if 'name = "gpui_macos"' not in manifest:
        raise SystemExit(f"unexpected GPUI crate manifest: {crate / 'Cargo.toml'}")
    source = crate / "src/window.rs"
    if EXPECTED_REV[:7] not in source.as_posix():
        raise SystemExit(f"gpui_macos is not from the pinned GPUI revision: {source}")

    content = source.read_text()
    replacements = ((OLD, NEW), *REPLACEMENTS)
    changed = False
    for old, new in replacements:
        if new in content:
            continue
        if old not in content:
            raise SystemExit(f"GPUI modal-session source does not match expected patch context: {source}")
        content = content.replace(old, new, 1)
        changed = True
    if changed:
        source.write_text(content)
        print(f"Applied tracked patch patches/gpui/0001-macos-modal-session-return-type.patch to {source}")
    else:
        print(f"GPUI macOS modal-session fix already applied: {source}")
    if "runModalSession: session" not in content:
        raise SystemExit(f"GPUI source does not match the expected patch context: {source}")
    return source


def main() -> int:
    patch_pinned_gpui()
    subprocess.run(
        ["cargo", "clean", "-p", "gpui_macos"], cwd=ROOT, env=TOOLCHAIN_ENV, check=True
    )
    action = sys.argv[1:] or ["run", "-p", "nyaterm-app", "--bin", "nyaterm"]
    if action[0] not in {"build", "run"}:
        raise SystemExit("usage: python3 scripts/dev/build_hwtools.py [build|run] [cargo args...]")
    args = action + ["-p", "nyaterm-app", "--bin", "nyaterm"] if len(action) == 1 else action
    return subprocess.run(["cargo", *args], cwd=ROOT, env=TOOLCHAIN_ENV).returncode


if __name__ == "__main__":
    raise SystemExit(main())
