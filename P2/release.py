"""Build the coursework archive from an explicit list of distributable files."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = "P2_79189_79922_v1.0"
PATTERNS = [
    "P2/*.md",
    "P2/*.py",
    "P2/requirements.txt",
    "P2/report/Report_P2.pdf",
    "P2/report/Report_P2.tex",
    "P2/data/README.md",
    "P2/src/*.py",
    "P2/tests/*.py",
    "P2/queries/*.sql",
    "P2/queries/*.json",
    "P2/queries/README.md",
    "P2/models/*.sql",
    "P2/models/*.json",
    "P2/models/*.xq",
    "P2/models/README.md",
    "P2/database/*.py",
    "P2/database/*.ps1",
    "Dev/tools/BaseX124.jar",
    "Dev/tools/ORIGIN.txt",
    "Dev/data/cultural_catalogue.xml",
    "Dev/xml_basex/catalogue.xsd",
    "Dev/postgresql/01_schema.sql",
    "Dev/postgresql/generated/*.sql",
    "z_Code/database/*.json",
    "z_Code/database/*.ps1",
    *[
        f"z_Code/scripts/{module}.py"
        for module in ("identity", "owners", "stays", "support", "rules", "install_tools")
    ],
]


def build():
    target = ROOT / (NAME + ".zip")
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            NAME + "/README.md",
            "Open [P2/README.md](P2/README.md) for setup and execution. The PDF is in P2/report/.",
        )
        for pattern in PATTERNS:
            paths = sorted(ROOT.glob(pattern))
            if not paths:
                raise FileNotFoundError(pattern)
            for path in paths:
                archive.write(path, NAME + "/" + path.relative_to(ROOT).as_posix())
    print(target)


if __name__ == "__main__":
    build()
