"""Pack the clean onedir build without transferring settings or app data."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    build = base / "dist/PromptDesk"
    assert (build / "PromptDesk.exe").is_file()
    target = build.parent / "PromptDesk-3.0.2-Windows-x64-Portable.zip"
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=5) as archive:
        for directory, prefix in [
            (build, "PromptDesk"),
            (base / "licenses", "PromptDesk/licenses"),
        ]:
            for path in sorted(directory.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(directory)
                    if directory == build and rel.parts[0] not in (
                        "PromptDesk.exe",
                        "_internal",
                    ):
                        raise ValueError(f"Unexpected build artifact: {rel}")
                    archive.write(path, prefix + "/" + rel.as_posix())
        archive.writestr("PromptDesk/portable.flag", "3.0.2")
    with ZipFile(target) as archive:
        assert archive.testzip() is None
