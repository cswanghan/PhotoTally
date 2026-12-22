"""Inventory and deterministic one-to-one comparison; source files are never modified."""
import hashlib
import os
import stat
import unicodedata
from collections import Counter, defaultdict, deque
from pathlib import Path

from . import __version__
from .motion import inspect_jpeg

IMAGES = set("jpg jpeg jpe heic heif avif png webp gif bmp tif tiff dng cr2 cr3 arw nef orf rw2 raf".split())
VIDEOS = set("mp4 mov m4v 3gp webm mkv avi mts m2ts mpg mpeg".split())
EXACT = {"same", "relocated"}


def _name(value):
    return unicodedata.normalize("NFC", value).casefold()


def _ext(path):
    return Path(path).suffix[1:].lower()


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _stamp(info):
    return _identity(info), info.st_ctime_ns


def _read(path, before):
    digest = hashlib.sha256()
    total = 0
    # A marker is a reason to inspect a lone MOV, not proof of pairing.
    markers = {b"com.apple.quicktime.content.identifier", b"com.apple.quicktime.still-image-time"}
    is_mov = _ext(path) == "mov"
    tail = b""
    with path.open("rb") as stream:
        # Windows can return creation time for lstat and change time for
        # fstat (python/cpython#157671). Compare ctime within each API.
        opened = os.fstat(stream.fileno())
        if _identity(opened) != _identity(before):
            raise OSError("changed")
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            digest.update(chunk)
            if is_mov and markers:
                window = tail + chunk
                markers = {marker for marker in markers if marker not in window}
                tail = window[-64:]
        motion = "live_marker" if is_mov and not markers else None
        if _ext(path) in {"jpg", "jpeg", "jpe"}:
            motion = inspect_jpeg(stream, total)
        if total != before.st_size or _stamp(os.fstat(stream.fileno())) != _stamp(opened):
            raise OSError("changed")
    if _stamp(path.lstat()) != _stamp(before):
        raise OSError("changed")
    return digest.hexdigest(), motion


def inventory(root, side="source", progress=None):
    files, skipped = {}, []
    ignored = 0
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = sorted(folder.iterdir(), key=lambda item: item.name)
        except OSError:
            skipped.append({"path": folder.relative_to(root).as_posix(), "reason": "unreadable"})
            continue
        for path in entries:
            rel = path.relative_to(root).as_posix()
            try:
                info = path.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
                    skipped.append({"path": rel, "reason": "link"})
                elif stat.S_ISDIR(info.st_mode):
                    stack.append(path)
                elif not stat.S_ISREG(info.st_mode):
                    skipped.append({"path": rel, "reason": "special"})
                elif path.name.startswith("._") or _ext(path) not in IMAGES | VIDEOS:
                    ignored += 1
                elif info.st_size == 0:
                    skipped.append({"path": rel, "reason": "empty"})
                else:
                    digest, motion = _read(path, info)
                    files[rel] = {"path": rel, "bytes": info.st_size, "sha256": digest, "motion": motion}
                    if progress and len(files) % 500 == 0:
                        progress(side, len(files))
            except OSError as error:
                reason = "changed_during_read" if str(error) == "changed" else "unreadable"
                skipped.append({"path": rel, "reason": reason})
    return files, skipped, ignored


def _group(files, paths, key):
    groups = defaultdict(list)
    for path in sorted(paths):
        groups[key(files[path])].append(path)
    return groups


def _content(item):
    return item["bytes"], item["sha256"]


def _hint(item):
    p = Path(item["path"])
    stem = _name(p.stem)
    # Common MotionBridge and Google suffixes. Normalize them only for explicitly
    # declared motion JPEGs and never count this hint as a byte match.
    if item["motion"] in {"bounded", "suspect", "unverified"} and stem.endswith((".mp", "_mp")):
        stem = stem[:-3]
    return stem, _ext(p) in IMAGES


def _pairs(source):
    """Candidate pairs only. Two unrelated files can also share a stem."""
    photos, movies = defaultdict(list), defaultdict(list)
    for name in source:
        path = Path(name)
        key = path.parent, _name(path.stem)
        ext = _ext(name)
        if ext in {"jpg", "jpeg", "heic", "heif"}:
            photos[key].append(name)
        elif ext == "mov":
            movies[key].append(name)
    for key in sorted(photos.keys() & movies.keys()):
        if len(photos[key]) == len(movies[key]) == 1:
            yield photos[key][0], movies[key][0]


def compare(source, target, progress=None):
    left, left_skips, ignored_left = inventory(Path(source), "source", progress)
    right, right_skips, ignored_right = inventory(Path(target), "target", progress)
    lhash = _group(left, left, _content)
    rhash = _group(right, right, _content)
    matched = {}
    remaining = set(right)
    # Reserve exact paths first. A renamed duplicate must never steal a better match.
    for key, originals in lhash.items():
        available = set(rhash.get(key, []))
        for name in originals:
            if name in available:
                matched[name] = name
                available.remove(name)
        by_name = defaultdict(deque)
        for path in sorted(available):
            by_name[_name(Path(path).name)].append(path)
        for name in originals:
            if name not in matched and by_name[_name(Path(name).name)]:
                partner = by_name[_name(Path(name).name)].popleft()
                matched[name] = partner
                available.remove(partner)
        rest = (name for name in originals if name not in matched)
        matched.update(zip(rest, sorted(available)))
    remaining.difference_update(matched.values())
    rows = []
    index = {}

    def row(status, src=None, dst=None, **extra):
        flags = []
        if src and src["motion"] == "bounded" and dst and not dst["motion"]:
            flags.append("motion_removed")
        if any(f and f["motion"] == "suspect" for f in (src, dst)):
            flags.append("motion_suspect")
        if any(f and f["motion"] == "unverified" for f in (src, dst)):
            flags.append("motion_unverified")
        result = dict(status=status, source=src, target=dst, flags=flags, **extra)
        rows.append(result)
        if src:
            index[src["path"]] = result

    unmatched = set(left) - matched.keys()
    for name, other in matched.items():
        row("same" if name == other else "relocated", left[name], right[other])
    for name in sorted(unmatched):
        key = _content(left[name])
        if key in rhash:
            row("fewer_copies", left[name], example=rhash[key][0])
    unmatched.difference_update(index)
    # Filename hints are never counted as byte matches. Only suggest a unique
    # candidate on both sides; reserve same relative paths before other hints.
    for name in sorted(unmatched & remaining):
        row("changed", left[name], right[name])
        remaining.remove(name)
    unmatched.difference_update(index)
    before = _group(left, unmatched, _hint)
    after = _group(right, remaining, _hint)
    for key, group in before.items():
        candidates = after.get(key, [])
        if len(group) == len(candidates) == 1:
            name, other = group[0], candidates[0]
            status = "changed" if _ext(name) == _ext(other) else "possible_transcode"
            row(status, left[name], right[other])
            remaining.remove(other)
        else:
            for name in group:
                row("missing", left[name])
    for name in sorted(remaining):
        row("extra", dst=right[name])

    reverse = {r["target"]["path"]: r for r in rows if r["target"]}
    pairs = 0
    for still, movie in _pairs(left):
        pairs += 1
        photo_row, mov_row = index[still], index[movie]
        photo_row["pair_source"], mov_row["pair_source"] = movie, still
        image, clip = photo_row["target"], mov_row["target"]
        if image and not clip and image["motion"] == "bounded":
            mov_row["flags"].append("possible_combined")
            mov_row["partner"] = image["path"]
        elif bool(image) != bool(clip):
            missing = mov_row if image else photo_row
            missing["flags"].append("orphan_still" if image else "orphan_movie")
            missing["partner"] = (image or clip)["path"]
        elif image and clip:
            a, b = Path(image["path"]), Path(clip["path"])
            if a.parent != b.parent or _name(a.stem) != _name(b.stem):
                mov_row["flags"].append("pair_split")
                mov_row["partner"] = image["path"]

    for still, movie in _pairs(right):
        photo_row, mov_row = reverse[still], reverse[movie]
        photo_row["pair_target"], mov_row["pair_target"] = movie, still
        if "motion_removed" in photo_row["flags"]:
            photo_row["flags"].remove("motion_removed")
            photo_row["flags"].append("possible_split")
    for side, files, lookup in [("source", left, index), ("target", right, reverse)]:
        for name, media in files.items():
            item = lookup[name]
            if media["motion"] == "live_marker" and "pair_" + side not in item:
                if "orphan_movie" not in item["flags"] and "pair_split" not in item["flags"]:
                    item["flags"].append("lone_mov_" + side)

    for side, skipped in [("source", left_skips), ("target", right_skips)]:
        for issue in skipped:
            row("skipped", issue=issue, side=side)
    for item in rows:
        item["review"] = item["status"] not in EXACT | {"extra"} or bool(item["flags"])
    rows.sort(key=lambda x: (
        not x["review"], not x["flags"], x["status"],
        (x["source"] or x["target"] or x["issue"])["path"]
    ))
    summary = {
        "source": len(left), "target": len(right), "exact": len(matched),
        "review": sum(item["review"] for item in rows), "pair_candidates": pairs,
        "skipped": len(left_skips) + len(right_skips),
        "ignored_source": ignored_left, "ignored_target": ignored_right,
        "source_bytes": sum(item["bytes"] for item in left.values()),
        "target_bytes": sum(item["bytes"] for item in right.values()),
        "status": dict(Counter(item["status"] for item in rows)),
        "flags": dict(Counter(flag for item in rows for flag in item["flags"])),
    }
    return {"schema": 1, "version": __version__, "summary": summary, "rows": rows}
