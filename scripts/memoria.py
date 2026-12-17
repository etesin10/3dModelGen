"""Gestion de memoria entre LM Studio y ComfyUI.

En el EVO-X3 la memoria es unificada: un LLM grande cargado en LM Studio (p.ej. qwen3-coder-next, 48 GB)
deja sin memoria a TRELLIS.2 ("paging file is too small"). Antes de la etapa 3D se descargan los
modelos de LM Studio y, al terminar el lote, se vuelven a cargar tal como estaban.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


class LMStudioMem:
    def __init__(self, cfg: dict, log=print):
        m = cfg.get("memoria", {})
        self.enabled = m.get("descargar_lmstudio_antes_de_3d", True)
        self.restore = m.get("restaurar_lmstudio_al_final", True)
        self.lms = m.get("lms_exe", str(Path.home() / ".lmstudio" / "bin" / "lms.exe"))
        self.log = log
        self.saved: list[dict] | None = None

    def _run(self, *args, timeout=600) -> str:
        r = subprocess.run([self.lms, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        return r.stdout

    def liberar(self) -> None:
        if not self.enabled or not Path(self.lms).exists():
            return
        try:
            loaded = json.loads(self._run("ps", "--json", timeout=60) or "[]")
        except Exception:
            return
        if not loaded:
            return
        if self.saved is None:  # recordar el estado original solo la primera vez
            self.saved = [{"key": x["modelKey"], "ctx": x.get("contextLength"), "ttl": x.get("ttlMs")} for x in loaded]
        self.log(f"  memoria: descargo de LM Studio {[x['modelKey'] for x in loaded]} para dejar sitio al 3D")
        self._run("unload", "--all", timeout=120)

    def restaurar(self) -> None:
        if not self.restore or not self.saved:
            return
        for m in self.saved:
            if m.get("ttl"):  # modelos cargados bajo demanda (JIT): no hace falta recargarlos
                continue
            args = ["load", m["key"], "-y"]
            if m.get("ctx"):
                args += ["-c", str(m["ctx"])]
            self.log(f"memoria: vuelvo a cargar {m['key']} en LM Studio")
            self._run(*args, timeout=900)
        self.saved = None
