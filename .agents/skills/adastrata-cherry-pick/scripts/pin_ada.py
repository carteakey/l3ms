"""Stage a qualified executable in the local release store. Never change serving configs."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(source, store):
    if source.name not in {"strata", "strata-poly", "strata-nemochonk"} or not os.access(source, os.X_OK):
        raise ValueError("expected an executable adastrata target")
    key = digest(source)
    target = store / key / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        copy = Path(folder) / source.name
        shutil.copyfile(source, copy)
        if digest(copy) != key:
            raise RuntimeError("binary changed while staging")
        copy.chmod(0o555)
        try:
            os.link(copy, target)
        except FileExistsError:
            if target.is_symlink() or digest(target) != key or not os.access(target, os.X_OK):
                raise RuntimeError(f"invalid existing release: {target}")
    return target


if __name__ == "__main__":
    print(stage(Path(sys.argv[1]), Path("vendor/adastrata-releases").resolve()))
