"""Sign Windows binaries before Conan records the package revision."""

# Conan loads this from CONAN_HOME/extensions/hooks because the filename starts
# with hook_. post_package runs after package() and before the package manifest
# hash, so the signature is part of the uploaded package.

import os
import subprocess  # nosec B404 - fixed argument lists only, never a shell
from pathlib import Path

SIGN_SUFFIXES = {".dll", ".exe"}


def post_package(conanfile):
    if os.environ.get("TOPAZ_CODE_SIGN", "").lower() not in ("1", "true", "yes"):
        return
    if os.name != "nt":
        return

    package_folder = Path(conanfile.package_folder)
    targets = sorted(
        path
        for path in package_folder.rglob("*")
        if path.is_file() and path.suffix.lower() in SIGN_SUFFIXES
    )
    if not targets:
        conanfile.output.info("No .dll or .exe files to sign")
        return

    keypair_alias = os.environ.get("KEYPAIR_ALIAS", "")
    keycert = os.environ.get("KEYCERT", "")
    if not keypair_alias or not keycert:
        raise RuntimeError("TOPAZ_CODE_SIGN is set but KEYPAIR_ALIAS or KEYCERT is missing")
    if not Path(keycert).is_file():
        raise RuntimeError(f"Signing certificate was not found at {keycert}")

    signtool = _find_signtool()
    description = f"Topaz {conanfile.name}" if getattr(conanfile, "name", None) else "Topaz"
    conanfile.output.highlight(f"Signing {len(targets)} Windows binary(s) with DigiCert KeyLocker")
    for target in targets:
        conanfile.output.info(f"Signing {target}")
        _run(
            conanfile,
            [
                signtool,
                "sign",
                "/tr",
                "http://timestamp.digicert.com",
                "/td",
                "SHA256",
                "/fd",
                "SHA256",
                "/d",
                description,
                "/csp",
                "DigiCert Signing Manager KSP",
                "/kc",
                keypair_alias,
                "/f",
                keycert,
                str(target),
            ],
        )
    for target in targets:
        conanfile.output.info(f"Verifying {target}")
        _run(conanfile, [signtool, "verify", "/pa", "/v", str(target)])


def _find_signtool():
    candidates = []
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if vswhere.is_file():
        completed = subprocess.run(  # nosec B603  # nosemgrep
            [str(vswhere), "-latest", "-find", r"**\x64\signtool.exe"],
            capture_output=True,
            text=True,
            check=False,
        )
        candidates.extend(line.strip() for line in completed.stdout.splitlines() if line.strip())
    if not candidates:
        kits = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
        if kits.is_dir():
            candidates.extend(str(path) for path in kits.glob(r"*\x64\signtool.exe"))
    candidates = [path for path in candidates if path.lower().endswith(r"\x64\signtool.exe") and Path(path).is_file()]
    if not candidates:
        raise RuntimeError("signtool.exe was not found. Install the Visual Studio Windows SDK on the agent.")
    return sorted(candidates)[-1]


def _run(conanfile, args):
    completed = subprocess.run(args, capture_output=True, text=True)  # nosec B603  # nosemgrep
    output = "\n".join(part.strip() for part in (completed.stdout, completed.stderr) if part and part.strip())
    if output:
        conanfile.output.info(output)
    if completed.returncode != 0:
        raise RuntimeError(f"{Path(args[0]).name} {args[1]} failed for {args[-1]} (exit {completed.returncode})")
