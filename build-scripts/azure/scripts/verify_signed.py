"""Fail unless every .dll/.exe in the latest cached topaz-ffmpeg conan package is validly signed."""

# Checks the latest revision in the local conan cache for a valid Authenticode signature.

import json
import subprocess  # nosec B404 - fixed argument lists only, never a shell
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from hook_sign_windows import SIGN_SUFFIXES, _find_signtool  # noqa: E402


def conan(*args):
    return subprocess.run(["conan", *args], capture_output=True, text=True, check=True).stdout.strip()  # nosec B603 B607  # nosemgrep


def package_refs(ref):
    listing = json.loads(conan("list", f"{ref}#latest:*", "--format=json"))
    for recipes in listing.values():
        for name, recipe in recipes.items():
            for rrev, revision in recipe.get("revisions", {}).items():
                for package_id in revision.get("packages", {}):
                    yield f"{name.split('#')[0]}#{rrev}:{package_id}"


def main():
    ref = f"topaz-ffmpeg/{sys.argv[1]}"

    prefs = list(package_refs(ref))
    if not prefs:
        print(f"##[error]No {ref} package found in the conan cache")
        return 1

    files = []
    for pref in prefs:
        folder = Path(conan("cache", "path", pref))
        print(f"Package: {pref} -> {folder}")
        files += sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in SIGN_SUFFIXES)
    if not files:
        print("##[error]No .dll or .exe files found in package")
        return 1

    signtool = _find_signtool()
    bad = 0
    for file in files:
        result = subprocess.run([signtool, "verify", "/pa", "/q", str(file)], capture_output=True, text=True)  # nosec B603  # nosemgrep
        print(f"{file}  {'valid' if result.returncode == 0 else 'NOT VALID'}")
        if result.returncode != 0:
            bad += 1

    print(f"Signed files: {len(files) - bad} / {len(files)}")
    if bad:
        print(f"##[error]{bad} file(s) are not validly signed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
