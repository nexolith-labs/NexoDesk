from __future__ import annotations

import tarfile
import zipfile
from pathlib import Path, PurePosixPath

FORBIDDEN_SUFFIXES = (".db", ".sqlite", ".sqlite3")
FORBIDDEN_NAMES = {".env"}


def _validate_names(names: list[str]) -> None:
    if not names:
        raise SystemExit("built distribution is empty")
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise SystemExit(f"unsafe distribution path: {name}")
        if path.name in FORBIDDEN_NAMES or path.name.endswith(FORBIDDEN_SUFFIXES):
            raise SystemExit(f"forbidden runtime data in distribution: {name}")


def main() -> None:
    wheels = sorted(Path("dist").glob("*.whl"))
    sdists = sorted(Path("dist").glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise SystemExit("expected exactly one wheel and one source distribution")
    with zipfile.ZipFile(wheels[0]) as wheel:
        wheel_names = wheel.namelist()
    with tarfile.open(sdists[0], "r:gz") as sdist:
        sdist_names = sdist.getnames()
    _validate_names(wheel_names)
    _validate_names(sdist_names)
    if not any(name.startswith("nexodesk/") for name in wheel_names):
        raise SystemExit("wheel does not contain the nexodesk package")
    if not any(name.startswith("simulator/") for name in wheel_names):
        raise SystemExit("wheel does not contain the simulator package")
    print(f"Inspected {wheels[0].name} and {sdists[0].name}.")


if __name__ == "__main__":
    main()
