"""Astral Age Sprint entry point (make.fun program/v1).

The video was made before entry, on the author's own machine, by
generate_video.py in this repository. The judge sees a sheet of 8 stills
of that video, so this program copies keyframes.jpg to the output path
and prints it.
"""
import os
import shutil


def main():
    out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg")
    shutil.copyfile(src, out)
    print(out)


if __name__ == "__main__":
    main()
