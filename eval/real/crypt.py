"""The physician-read cases are kept encrypted in the repository (eval/real/cases.jsonl.gpg).

The cases are simulated: the reading scripts come from public teaching material, and no
patient data is involved. What is new is a real physician's dictation of them (their own voice,
as the ASR heard it), so the team keeps that file encrypted: only the AES-256 copy is
committed; the plain ``cases.jsonl`` is git-ignored and never needs to exist on disk. The key is
a random file outside the repository, shared with the team out of band (never by git):

    %USERPROFILE%\\.v2t\\real-cases.key      (or the path in V2T_REAL_CASES_KEY)

    uv run --all-extras python eval/real/crypt.py new-key          # once, on the first machine
    uv run --all-extras python eval/real/crypt.py encrypt          # cases.jsonl -> .gpg, removes it
    uv run --all-extras python eval/real/crypt.py decrypt          # .gpg -> cases.jsonl, to edit

Uses the gpg that ships with Git for Windows (symmetric AES-256), so no Python dependency.
"""

import base64
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAIN = HERE / "cases.jsonl"
SEALED = HERE / "cases.jsonl.gpg"
_GIT_GPG = Path(r"C:\Program Files\Git\usr\bin\gpg.exe")


def key_path() -> Path:
    env = os.environ.get("V2T_REAL_CASES_KEY")
    return Path(env) if env else Path.home() / ".v2t" / "real-cases.key"


def has_key() -> bool:
    return key_path().is_file() and _gpg() is not None


def _gpg() -> str | None:
    found = shutil.which("gpg")
    if found:
        return found
    return str(_GIT_GPG) if _GIT_GPG.is_file() else None


def _run(args: list[str], data: bytes) -> bytes:
    gpg = _gpg()
    if gpg is None:
        raise RuntimeError("gpg not found (install Git for Windows or GnuPG)")
    base = [gpg, "--batch", "--yes", "--quiet", "--no-symkey-cache", "--pinentry-mode", "loopback"]
    key = ["--passphrase-file", str(key_path())]
    done = subprocess.run([*base, *key, *args], input=data, capture_output=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.decode("utf-8", "replace").strip() or "gpg failed")
    return done.stdout


def read_cases_text() -> str:
    """The plain cases: the decrypted file in memory, or a local plain copy being edited."""
    if PLAIN.is_file():
        return PLAIN.read_text("utf-8")
    return _run(["--decrypt"], SEALED.read_bytes()).decode("utf-8")


def encrypt() -> None:
    sealed = _run(["--symmetric", "--cipher-algo", "AES256"], PLAIN.read_bytes())
    SEALED.write_bytes(sealed)
    PLAIN.unlink()
    print(f"encrypted -> {SEALED.name}; plain copy removed")


def decrypt() -> None:
    PLAIN.write_text(read_cases_text(), "utf-8", newline="\n")
    print(f"decrypted -> {PLAIN.name} (git-ignored); run `encrypt` when done")


def new_key() -> None:
    path = key_path()
    if path.exists():
        sys.exit(f"{path} exists; not overwritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(base64.b64encode(secrets.token_bytes(32)).decode() + "\n", "ascii")
    print(f"new key -> {path}; share it with the team outside git")


if __name__ == "__main__":
    commands = {"encrypt": encrypt, "decrypt": decrypt, "new-key": new_key}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(f"usage: crypt.py {{{'|'.join(commands)}}}")
    commands[sys.argv[1]]()
