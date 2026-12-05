"""Copy receipt files that have no cloud copy yet to the archive (D083), and list them without --copy.

    python -m app.archive_files          # only lists them
    python -m app.archive_files --copy   # copies them

Needed once, for the files saved before the archive was turned on, and again whenever a copy after a reading failed
(the backend logs it and leaves the file on the laptop). Safe to repeat: a file already copied is not listed again.
Needs FILE_ARCHIVE=azure and the connection string in backend/.env.
"""

import argparse
import logging

from app.api.container import Container
from app.infrastructure.config import Settings
from app.main import build_container


def main(argv: list[str] | None = None, container: Container | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.archive_files", description=__doc__.splitlines()[0])
    parser.add_argument("--copy", action="store_true", help="copy the files instead of only listing them")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)

    settings = Settings()
    if container is None and settings.file_archive.strip().lower() != "azure":
        print('FILE_ARCHIVE is not "azure" in backend/.env: there is no archive to copy to.')
        return 1
    receipts = (container or build_container(settings)).receipts
    found = receipts.archive_missing_files(copy=args.copy)
    verb = "Copied" if args.copy else "Would copy"
    for paths in found.values():
        for path in paths:
            print(f"{verb} {path}")
    print(f"{verb} {sum(len(paths) for paths in found.values())} file(s).")
    if not args.copy and found:
        print("Run again with --copy to copy them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
