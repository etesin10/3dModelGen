"""'Cerebro' del agente: mejora prompts y revisa calidad con un LLM intercambiable.

Proveedores:
  claude   -> API de Anthropic (SDK oficial)
  lmstudio -> LM Studio local (API compatible OpenAI, via HTTP)
  ninguno  -> sin IA: solo reglas fijas
Si el proveedor elegido falla, el agente sigue con reglas fijas (nunca se bloquea).
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import requests

SYSTEM = (
    "Eres el director tecnico de un pipeline que convierte imagenes en modelos 3D mid-poly "
    "para videojuegos en Unreal Engine. Respondes SIEMPRE con un unico objeto JSON valido, sin texto extra."
)

PROMPT_MEJORA = """Convierte esta descripcion en un prompt en ingles para un generador de imagenes.
Objetivo: una imagen de referencia para generar un modelo 3D de UN solo objeto.
Reglas: describe forma, materiales, colores y estilo; objeto completo, centrado, fondo blanco liso,
luz de estudio uniforme, sin sombras, sin texto, sin otros objetos. Maximo 70 palabras.
Descripcion: {texto}
Responde: {{"prompt": "..."}}"""

PROMPT_REVISION_REF = """Revisa esta imagen de referencia para generar un modelo 3D.
Objetivo del usuario: {objetivo}
Criterios: un solo objeto, completo (no cortado por los bordes), centrado, fondo liso y claro,
silueta legible, sin texto ni objetos extra, coherente con el objetivo.
Problemas detectados por reglas automaticas: {reglas}
Responde: {{"ok": true|false, "puntuacion": 0-10, "problemas": ["..."],
"ajuste_prompt": "frase corta en ingles para corregir el prompt, o vacio"}}"""

PROMPT_REVISION_3D = """La primera imagen es la referencia; la segunda es un render del modelo 3D generado.
Objetivo: {objetivo}
Estadisticas de la malla: {stats}
Criterios: la forma general coincide, no faltan partes grandes, no hay agujeros ni basura flotante,
la textura se parece a la referencia (si aplica), apto como asset mid-poly de juego.
Responde: {{"ok": true|false, "puntuacion": 0-10, "problemas": ["..."],
"accion": "aceptar" | "reintentar_3d" | "regenerar_referencia"}}"""


def _b64(path: Path) -> tuple[str, str]:
    data = Path(path).read_bytes()
    mt = "image/png" if str(path).lower().endswith(".png") else "image/jpeg"
    return base64.standard_b64encode(data).decode(), mt


def _parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError(f"sin JSON en la respuesta: {text[:200]}")
    return json.loads(m.group(0))


class Brain:
    def __init__(self, cfg: dict, log=print):
        self.cfg = cfg["llm"]
        self.proveedor = self.cfg["proveedor"]
        self.log = log
        self._client = None

    # ---------------------------------------------------------- backends
    def _claude(self, prompt: str, images: list[Path]) -> dict:
        import anthropic
        if self._client is None:
            self._client = anthropic.Anthropic()
        content = []
        for p in images:
            data, mt = _b64(p)
            content.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": data}})
        content.append({"type": "text", "text": prompt})
        c = self.cfg["claude"]
        resp = self._client.beta.messages.create(
            model=c["modelo"],
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": c.get("esfuerzo", "medium")},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("Claude rechazo la peticion")
        text = "".join(b.text for b in resp.content if b.type == "text")
        return _parse_json(text)

    def _lmstudio(self, prompt: str, images: list[Path]) -> dict:
        c = self.cfg["lmstudio"]
        model = c["modelo_vision"] if images else c["modelo_texto"]
        content: list | str
        if images:
            content = [{"type": "text", "text": prompt}]
            for p in images:
                data, mt = _b64(p)
                content.append({"type": "image_url", "image_url": {"url": f"data:{mt};base64,{data}"}})
        else:
            content = prompt
        r = requests.post(c["url"].rstrip("/") + "/chat/completions", timeout=c.get("timeout_s", 180), json={
            "model": model, "temperature": 0.2, "max_tokens": 1500,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        })
        r.raise_for_status()
        return _parse_json(r.json()["choices"][0]["message"]["content"])

    def ask(self, prompt: str, images: list[Path] | None = None) -> dict | None:
        """Devuelve el JSON del LLM, o None si no hay LLM o fallo (=> reglas fijas)."""
        if self.proveedor == "ninguno":
            return None
        try:
            fn = self._claude if self.proveedor == "claude" else self._lmstudio
            return fn(prompt, images or [])
        except Exception as e:  # el pipeline nunca se cae por el LLM
            self.log(f"  [LLM {self.proveedor}] no disponible ({type(e).__name__}: {str(e)[:160]}); uso reglas fijas")
            return None

    # ---------------------------------------------------------- tareas
    def mejorar_prompt(self, texto: str) -> str:
        r = self.ask(PROMPT_MEJORA.format(texto=texto))
        base = (r or {}).get("prompt") or texto
        return base

    def revisar_referencia(self, img: Path, objetivo: str, reglas: list[str]) -> dict | None:
        return self.ask(PROMPT_REVISION_REF.format(objetivo=objetivo, reglas=reglas or "ninguno"), [img])

    def revisar_3d(self, ref: Path, render: Path, objetivo: str, stats: dict) -> dict | None:
        return self.ask(PROMPT_REVISION_3D.format(objetivo=objetivo, stats=json.dumps(stats)), [ref, render])
