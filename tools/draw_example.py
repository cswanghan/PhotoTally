"""Optional: regenerate the tiny bundled illustrations. Requires FFmpeg with libx264."""
import math
import subprocess
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "phototally" / "example"
W, H = 192, 128


def scene(frame):
    x = 43 + frame * 4
    y = 97 + round(1.5 * math.sin(frame))
    pixels = bytearray()
    for j in range(H):
        for i in range(W):
            shade = 0x5150B2 if j < 35 else 0xF59789 if j < 61 else 0xFFD894
            if (i - 135) ** 2 + (j - 54) ** 2 < 27 ** 2:
                shade = 0xFFF3C6
            if j > 67 + 8 * math.sin(i / 23) + 4 * math.cos(i / 32):
                shade = 0x53438B
            if j > 74:
                shade = 0x43A6C4 if j < 97 else 0x2C73A0
                if (j % 6 == 0 and abs(i - 135 + 6 * math.sin(j + frame)) < 15):
                    shade = 0xFFF0B6
            if -33 < j - y < 0 and -(33 + j - y) * 0.55 < i - x < 0:
                shade = 0xFFF2D9
            if -24 < j - y < 0 and 2 < i - x < 2 + (24 + j - y) * 0.6:
                shade = 0xF75F6F
            if 1 <= j - y <= 6 and abs(i - x) < 24 - (j - y):
                shade = 0x142A59
            pixels.extend(shade.to_bytes(3, "big"))
    return pixels


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", "10", "-i", "pipe:0"]
    frames = [scene(i) for i in range(20)]
    subprocess.run(command + ["-frames:v", "1", "-q:v", "2", str(OUT / "sail.jpg")],
                   input=frames[10], check=True)
    subprocess.run(command + ["-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                               "-crf", "20", str(OUT / "sail.mp4")],
                   input=b"".join(frames), check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "sail.mp4"),
                    "-c", "copy", str(OUT / "sail.mov")], check=True)


if __name__ == "__main__":
    main()
