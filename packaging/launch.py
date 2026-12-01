"""Ponto de entrada do executável empacotado (flet pack / PyInstaller)."""

import multiprocessing
import os
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # executável sem console: stdout/stderr são None e quebrariam logging e yt-dlp
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115

    from youtube_audio_downloader import main

    main()
