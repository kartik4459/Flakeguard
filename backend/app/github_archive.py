"""Inspect bounded ZIP members in memory. Archive paths never become filesystem paths."""
from io import BytesIO
from pathlib import PureWindowsPath
import stat
import zipfile
import zlib

from .github_client import MAX_ARCHIVE
from .reports import MAX_BYTES

MAX_ENTRIES = 200
MAX_EXPANDED = 32 * 1024 * 1024


def xml_members(content):
    if len(content) > MAX_ARCHIVE:
        raise ValueError("Compressed artifact exceeds the size limit.")
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ENTRIES or sum(item.file_size for item in entries) > MAX_EXPANDED:
                raise ValueError("Artifact exceeds expanded size or entry count limit.")
            files = []
            names = set()
            for item in entries:
                path = item.orig_filename
                parts = path.rstrip("/").split("/")
                kind = stat.S_IFMT(item.external_attr >> 16)
                if (any(part in ("", ".", "..") for part in parts) or "\\" in path or ":" in path
                        or PureWindowsPath(path).drive or any(ord(c) < 32 for c in path)
                        or kind not in (0, stat.S_IFREG, stat.S_IFDIR) or item.flag_bits & 1
                        or path in names or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError("Unsupported or unsafe ZIP member.")
                names.add(path)
                if not item.is_dir() and path.lower().endswith(".xml"):
                    if item.file_size > MAX_BYTES:
                        raise ValueError("XML member exceeds the size limit.")
                    files.append((path, archive.read(item)))
            return files
    except (zipfile.BadZipFile, OSError, EOFError, zlib.error, NotImplementedError) as error:
        raise ValueError("Malformed or unsupported ZIP archive.") from error
