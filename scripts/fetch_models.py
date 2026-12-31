"""Download the fine-tuned CodeBERT weights (kept out of git) when they are not already present.

The archive layout is handled leniently: files may sit at the top level or inside one folder, and
Windows-style backslashes in entry names are accepted."""
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

URL = os.environ.get(
    "FLOWSENTINEL_MODEL_URL",
    "https://github.com/Sruthi1230/flowsentinel/releases/download/models-v1/codebert.zip")
DEST = Path("artifacts/codebert")


def _norm(name):
    n = name.replace("\\", "/")
    while n.startswith("./"):
        n = n[2:]
    return n.lstrip("/")


def extract(archive, dest):
    dest = Path(dest)
    with zipfile.ZipFile(archive) as z:
        entries = [(i, _norm(i.filename)) for i in z.infolist() if not i.is_dir()]
        roots = [n for _, n in entries if n == "config.json" or n.endswith("/config.json")]
        if not roots:
            sample = ", ".join(n for _, n in entries[:10])
            sys.exit(f"config.json not found in the archive. It contains: {sample}")
        prefix = min(roots, key=len)[: -len("config.json")]
        base = dest.resolve()
        for info, n in entries:
            if not n.startswith(prefix):
                continue
            target = (dest / n[len(prefix):]).resolve()
            if base not in target.parents:
                continue  # never write outside the destination
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def main():
    if (DEST / "config.json").exists():
        print(f"{DEST} already present, nothing to download")
        return
    DEST.mkdir(parents=True, exist_ok=True)
    print(f"downloading {URL}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "codebert.zip"
        urllib.request.urlretrieve(URL, archive)
        extract(archive, DEST)
    if not (DEST / "config.json").exists():
        sys.exit("extraction finished but config.json is missing")
    print("done")


if __name__ == "__main__":
    main()