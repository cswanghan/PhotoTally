<h1 align="center"><img src="docs/banner.svg" width="100%" alt="PhotoTally — Check what made it across"></h1>

[![CI](https://github.com/cswanghan/PhotoTally/actions/workflows/ci.yml/badge.svg)](https://github.com/cswanghan/PhotoTally/actions/workflows/ci.yml) · [简体中文](README.md) · [MIT](LICENSE)

Did the video half of each Live Photo survive your phone switch? **PhotoTally compares two local photo exports and lists files worth checking.** It recognizes renamed originals, counts duplicate copies and flags changed content, separated Live Photo components and suspicious Motion Photo video ranges.

Runs offline with the Python standard library. No account, upload, media editing or automatic deletion.

## Try the demo

Download and extract the [source ZIP](https://github.com/cswanghan/PhotoTally/archive/refs/heads/main.zip). Open a terminal at the repository root with Python 3.10 or newer. On Windows, replace `python3` with `py -3`.

```sh
python3 -m phototally demo -o demo-output --lang en --open
```

The [original sailboat animation](phototally/example) supplies two tiny exports, including one deliberately truncated Motion Photo. Expect **8 source files, 6 target files, 3 exact matches and 5 items to review**. Select All and search for `Trip.jpg` to find its original name, `Sunset.jpg`. Expand `IMG_0001.MOV` to find the surviving still.

<details>
<summary>Preview the demo report</summary>

![Offline report showing a missing Live Photo movie, suspect Motion Photo video and missing duplicate](docs/report-en.png)

</details>

## Audit a transfer

1. Fully download and extract both exports into separate folders, for example original files from Apple Photos and an export from Google Takeout. Place separate archive parts in their own subfolders to avoid name collisions. Avoid scanning a live, syncing library.
2. Supply the original export first, then the destination. Choose a **new** report folder outside both trees.

```sh
python3 -m phototally compare "/Volumes/Backup/Originals" "/Volumes/Backup/Takeout" -o comparison --lang en --open
```

3. Open `comparison/index.html`. Resolve skipped files first, then check Motion & pairs. Expand a row to see suggestions, relative paths and SHA-256 hashes. Save selection exports all filtered rows as JSON. The full inventory is in `comparison/audit.json`.

**Keep both originals and backups.** A missing file may have been re-encoded, omitted during export or repackaged. Files absent from both exports cannot be detected. Reports contain relative paths and fingerprints, which can reveal private information.

## Interpret the findings

| Finding | Evidence and follow-up |
| --- | --- |
| Exact match | File size and full SHA-256 match. Each copy is used once, with priority given to the same path, then filename. Renames and moves still count. |
| Fewer copies | More instances of the same content exist in the source. Check deduplication and album membership. |
| Bytes differ / possible conversion | Same relative path, or an unambiguous file stem within unmatched photos or videos. An extension change suggests conversion. Metadata edits can change bytes too. |
| Still or movie only | A unique JPG/HEIC and MOV sharing a folder and stem form a candidate pair. A missing half, split names, or a lone MOV with Live Photo markers warrants inspection. |
| Possibly merged / separated | A still/MOV pair may correspond to a single motion JPEG with a matching stem. Recognizes common `.MP` and `_MP` suffixes. Verify playback. |
| Video range suspect | The JPEG declares motion but its tail or MP4 box layout fails a structural check. Download again and compare on the original device. |

Counts refer to files. The match rate uses successfully read source media as the denominator. Even byte matches can require review when components have been separated. Target-only files appear separately.

## Scope

- A [media extension list](phototally/audit.py) selects common photo, RAW and video formats. Hashing reads 1 MiB chunks. Inventory and report memory scale with file count. ZIPs, JSON sidecars, albums and edits are outside the audit. Empty, unreadable, changing files and links are listed as skipped.
- Pairing is a heuristic. The MOV scan searches for two QuickTime metadata key names and does not verify matching asset IDs. Standard JPEG XMP and legacy MicroVideo checks inspect `ftyp`, `moov` and `mdat` boundaries without decoding. Samsung SEF declarations may be marked unverified. HEIC, AVIF and other supported extensions still get file-level comparison.
- Omit `--open` to skip the browser. The viewer can switch between English and Chinese. Exit status is 0 on completion, 1 for review items with `compare --strict`, and 2 for errors, conflicting output paths or no readable source media.

## Test and contribute

```sh
python3 -m unittest discover -s tests -v
```

Tests cover duplicate counts, swapped names, Unicode, ambiguous candidates, truncated motion JPEGs, HTML injection and directory safety. The demo runs without FFmpeg. Only [regenerating the sample art](tools/draw_example.py) requires FFmpeg with libx264. Please share minimal synthetic reproductions and keep private photos and reports off public issues.

## References

Apple documents [two-part Live Photo exports](https://support.apple.com/guide/photos/pht6e157c5f/mac) and [cross-service transfer limitations](https://support.apple.com/en-us/118257). Google explains [file timestamps and separate JSON metadata](https://support.google.com/photos/answer/3024190?hl=en), which is why timestamps never establish a match. JPEG checks follow the [Android Motion Photo format](https://developer.android.com/media/platform/motion-photo-format). [immich-go #1473](https://github.com/simulot/immich-go/issues/1473) illustrates a real same-path collision across Takeout volumes.
