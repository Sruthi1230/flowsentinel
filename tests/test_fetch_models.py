import importlib.util
import zipfile
from pathlib import Path


def _load():
    spec = importlib.util.spec_from_file_location("fetch_models", Path("scripts/fetch_models.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_flat_nested_and_backslash_layouts(tmp_path):
    mod = _load()
    layouts = [["config.json", "model.safetensors"],
               ["codebert/config.json", "codebert/model.safetensors"],
               ["codebert\\config.json", "codebert\\model.safetensors"]]
    for i, names in enumerate(layouts):
        archive = tmp_path / f"a{i}.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for n in names:
                z.writestr(n, "x")
        dest = tmp_path / f"out{i}"
        mod.extract(archive, dest)
        assert (dest / "config.json").exists() and (dest / "model.safetensors").exists()