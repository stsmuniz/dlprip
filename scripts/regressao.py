"""Bateria de regressão antes de um release (§21, §25).

Uso (na raiz do projeto):
    uv run python scripts/regressao.py [--rapido]

Executa, com configurações e downloads isolados numa pasta temporária:
  1. testes unitários;
  2. testes de integração (rede; conteúdo CC-BY da Blender);
  3. autoteste online;
  4. smokes visuais (telas, pesquisa, playlist, cookies falsos) com screenshots.
--rapido pula os itens 2 e 4. Ao final, imprime um resumo e a pasta com os screenshots.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIDEO = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
PLAYLIST = "https://www.youtube.com/playlist?list=PLav47HAVZMjnTFVZL-aImCQIC0uLZtNCz"
WATCH_WITH_LIST = "https://www.youtube.com/watch?v=YE7VzlLtp-4&list=PLav47HAVZMjnTFVZL-aImCQIC0uLZtNCz"


def run(name: str, cmd: list[str], env: dict, timeout: int, smoke_log: Path | None = None):
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
        ok = proc.returncode == 0
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-1:] or [""]
    except subprocess.TimeoutExpired:
        ok, tail = False, ["tempo esgotado"]
    if smoke_log is not None:  # smokes sempre saem com 0; o veredito está no log
        text = smoke_log.read_text("utf-8") if smoke_log.exists() else ""
        ok = ok and "SMOKE OK" in text
        tail = [line for line in text.splitlines() if "SMOKE" in line][-1:] or ["sem log"]
    return name, ok, time.monotonic() - started, tail[0][:110]


def main() -> int:
    quick = "--rapido" in sys.argv
    work = Path(tempfile.mkdtemp(prefix="yad-regressao-"))
    env = {**os.environ, "YAD_CONFIG_DIR": str(work / "config"), "PYTHONIOENCODING": "utf-8"}
    py = [sys.executable]
    steps = [("unitários", py + ["-m", "pytest", "-q"], 300, None)]
    if not quick:
        steps.append(("integração (rede)", py + ["-m", "pytest", "-q", "-m", "integration"], 900, None))
    steps.append(("autoteste online", py + ["-m", "youtube_audio_downloader", "--self-test", "--online"],
                  300, None))
    if not quick:
        shots = work / "screenshots"
        steps += [
            ("smoke: telas + download", py + ["spikes/ui_smoke.py", str(shots / "telas"), VIDEO,
                                              str(work / "dl" / "telas")], 600, shots / "telas" / "smoke.log"),
            ("smoke: pesquisa", py + ["spikes/ui_smoke_search.py", str(shots / "pesquisa"),
                                      "blender open movie"], 600, shots / "pesquisa" / "smoke.log"),
            ("smoke: playlist", py + ["spikes/ui_smoke_playlist.py", str(shots / "playlist"), PLAYLIST,
                                      str(work / "dl" / "playlist"), WATCH_WITH_LIST], 900,
             shots / "playlist" / "smoke.log"),
            ("smoke: cookies (falsos)", py + ["spikes/ui_smoke_cookies.py", str(shots / "cookies")], 300,
             shots / "cookies" / "smoke.log"),
        ]

    results = []
    for name, cmd, timeout, smoke_log in steps:
        print(f"→ {name}...", flush=True)
        results.append(run(name, cmd, env, timeout, smoke_log))

    print("\n=== Regressão ===")
    for name, ok, secs, tail in results:
        print(f"[{'OK ' if ok else 'FALHA'}] {name:<26} {secs:6.1f}s  {tail}")
    failed = sum(1 for r in results if not r[1])
    print(f"\nArtefatos (config, logs, screenshots): {work}")
    print("REGRESSÃO OK" if not failed else f"REGRESSÃO COM {failed} FALHA(S)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
