import hashlib
import os
import platform
import sys
import zipfile
from fnmatch import fnmatch
from pathlib import Path
from subprocess import call
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

GH_REPO = "https://github.com/vale-cli/vale"

UNIX = platform.system() != "Windows"

GO_MOD = os.environ["VALE_GO_MOD"]
LICENSE_IGNORE = os.environ["LICENSE_IGNORE"].split()
PREFIX = Path(os.environ["PREFIX"])
SRC_DIR = Path(os.environ["SRC_DIR"])
PKG_VERSION = os.environ["PKG_VERSION"]

GRAMMARS = PREFIX / "share/vale/styles/config/grammars"
CHECKSUMS = SRC_DIR / os.environ["CHECKSUMS"]


def main() -> int:
    os.environ["GOPATH"] = f"{SRC_DIR}"
    return grammars() or build() or licenses()


def build() -> int:
    args = [
        "go",
        "build",
        "-v",
        "--buildmode=pie",
        "-trimpath",
        "-modcacherw",
        "-ldflags",
        f"-s -w -X main.version={PKG_VERSION}",
        "-o",
        (PREFIX / "bin/vale" if UNIX else PREFIX / "Library/bin/vale.exe"),
        "./cmd/vale",
    ]
    return do(args, cwd=SRC_DIR / "src" / GO_MOD)


def licenses() -> int:
    args = [
        "go-licenses",
        "save",
        "./cmd/vale",
        "--save_path",
        SRC_DIR / "license-files",
        *[f"--ignore={i}" for i in LICENSE_IGNORE],
    ]
    return do(args, cwd=SRC_DIR / "src" / GO_MOD)


def grammars() -> int:
    GRAMMARS.mkdir(parents=True)

    with TemporaryDirectory() as td:
        tdp = Path(td)
        for line in CHECKSUMS.read_text(encoding="utf-8").splitlines():
            expect_sha256, fn = line.split()
            if fnmatch(fn, "grammar-*.zip"):
                error = fetch_grammar(fn, expect_sha256, tdp)
                if error:
                    print(error)
                    return 1

    print(
        "grammars:\n",
        "\n\t".join(["", *map(str, sorted(GRAMMARS.glob("*.wasm")))]),
        flush=True,
    )
    return 0


def fetch_grammar(fn: str, expect_sha256: str, tdp: Path) -> str | None:
    lang = fn.split(".", 1)[0].removeprefix("grammar-")
    wasm = GRAMMARS / f"{lang}.wasm"
    url = f"{GH_REPO}/releases/download/v{PKG_VERSION}/{fn}"
    dest = tdp / fn
    print("... fetching", url)
    print("  ... expected:", expect_sha256, flush=True)
    urlretrieve(url, dest)
    with dest.open("rb") as fp:
        sha256 = hashlib.file_digest(fp, hashlib.sha256).hexdigest()
        print("  ... observed:", sha256, flush=True)
        if sha256 != expect_sha256:
            return "!!! hash mismatch"

    with zipfile.ZipFile(dest) as z:
        for member in z.filelist:
            if member.filename.endswith(wasm.name):
                wasm.write_bytes(z.read(member))
                return None

    return f"!!! failed to find {wasm.name}"


def do(args: list[str | Path], cwd: Path | None = None) -> int:
    str_args = list(map(str, args))
    print("\n\n>>>", *str_args, "\n\n", flush=True)
    rc = call(str_args, cwd=cwd)
    print("\n\n<<< RC", rc, "\n\n", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
