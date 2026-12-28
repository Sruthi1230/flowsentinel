"""Download the fine-tuned CodeBERT weights (kept out of git) when they are not already present."""
import os
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

URL = os.environ.get(
    "FLOWSENTINEL_MODEL_URL",
    "https://github.com/Sruthi1230/flowsentinel/releases/download/models-v1/codebert.zip")
DEST = Path("artifacts/codebert")


def main():
    if (DEST / "config.json").exists():
        print(f"{DEST} already present, nothing to download")
        return
    DEST.mkdir(parents=True, exist_ok=True)
    print(f"downloading {URL}")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "codebert.zip"
        urllib.request.urlretrieve(URL, archive)
        with zipfile.ZipFile(archive) as z:
            z.extractall(DEST)
    if not (DEST / "config.json").exists():
        sys.exit("download finished but config.json is missing: check the zip layout")
    print("done")


if __name__ == "__main__":
    main()