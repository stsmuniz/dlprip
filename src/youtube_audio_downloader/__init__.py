def main() -> None:
    """Ponto de entrada: abre o app ou, com --self-test, roda o autoteste sem interface."""
    import sys

    if "--self-test" in sys.argv[1:]:
        from youtube_audio_downloader.selftest import main as self_test

        self_test()
        return
    from youtube_audio_downloader.app import run

    run()
