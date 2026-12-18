"""Pipeline3D: imagen o texto -> referencia pulida -> modelo 3D -> mid-poly listo para Unreal.

Orquestado con LangGraph como un agente con chequeos de calidad y reintentos autonomos.
El "cerebro" (LLM) es intercambiable: Claude, LM Studio local, o ninguno (solo reglas).

Uso:
  python pipeline.py                      # procesa todo lo que haya en 01_entrada
  python pipeline.py --archivo foo.png    # un solo archivo
  python pipeline.py --llm claude         # elegir cerebro: claude | lmstudio | ninguno
  python pipeline.py --motor hunyuan      # elegir motor 3D: trellis | hunyuan
  python pipeline.py --vigilar            # quedarse vigilando la carpeta de entrada
  python pipeline.py --grafo              # guardar el diagrama del grafo (docs/grafo.md)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, TypedDict

import yaml
from langgraph.graph import END, START, StateGraph

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import workflows  # noqa: E402
from brain import Brain  # noqa: E402
from checks import check_mesh, check_reference  # noqa: E402
from comfy_client import Comfy, ComfyError  # noqa: E402
from memoria import LMStudioMem  # noqa: E402

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
TXT_EXT = {".txt", ".md"}
D_IN = ROOT / "01_entrada"
D_REF, D_RAW, D_OUT, D_DONE, D_LOG = (ROOT / d for d in
                                      ("02_referencia", "03_malla_bruta", "04_listo_unreal", "05_procesados", "logs"))


class Estado(TypedDict, total=False):
    entrada: str            # ruta del archivo de entrada
    modo: str               # "imagen" | "texto"
    nombre: str             # nombre del asset
    objetivo: str           # que se quiere conseguir (texto del usuario)
    prompt: str             # prompt actual para la referencia
    referencia: str         # imagen de referencia aceptada / actual
    semilla_ref: int
    semilla_3d: int
    intentos_ref: int
    intentos_3d: int
    motor: str
    malla_bruta: str
    stats_malla: dict
    stats_final: dict
    problemas: list[str]
    siguiente: str          # decision del revisor
    historial: list[dict]   # traza de decisiones del agente
    carpeta_salida: str     # carpeta final en 04_listo_unreal
    estado_final: str       # "ok" | "con_avisos" | "error"
    error: str


# ============================================================ utilidades
class Ctx:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        D_LOG.mkdir(exist_ok=True)
        self.logfile = D_LOG / f"pipeline_{dt.datetime.now():%Y%m%d}.log"
        self.brain = Brain(cfg, self.log)
        self.comfy = Comfy(cfg, self.log)
        self.mem = LMStudioMem(cfg, self.log)

    def log(self, msg: str) -> None:
        line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
        print(line, flush=True)
        with open(self.logfile, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def _h(s: Estado, paso: str, **info) -> list[dict]:
    return (s.get("historial") or []) + [{"paso": paso, "hora": f"{dt.datetime.now():%H:%M:%S}", **info}]


# ============================================================ nodos del grafo
def build_graph(ctx: Ctx):
    cfg = ctx.cfg
    ag = cfg["agente"]

    def preparar(s: Estado) -> Estado:
        p = Path(s["entrada"])
        modo = "imagen" if p.suffix.lower() in IMG_EXT else "texto"
        nombre = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in p.stem)[:40]
        if modo == "texto":
            objetivo = p.read_text(encoding="utf-8", errors="ignore").strip()
        else:  # descripcion opcional junto a la imagen: foo.png + foo.txt
            side = p.with_suffix(".txt")
            objetivo = side.read_text(encoding="utf-8").strip() if side.exists() else f"modelo 3D del objeto de la imagen '{p.stem}'"
        ctx.log(f"== {nombre}: modo {modo} | objetivo: {objetivo[:100]}")
        return {"modo": modo, "nombre": nombre, "objetivo": objetivo, "intentos_ref": 0, "intentos_3d": 0,
                "semilla_ref": ag["semilla_inicial"], "semilla_3d": ag["semilla_inicial"],
                "motor": s.get("motor") or cfg["motor_3d"], "historial": _h(s, "preparar", modo=modo)}

    def mejorar_prompt(s: Estado) -> Estado:
        prompt = ctx.brain.mejorar_prompt(s["objetivo"])
        prompt = f"{prompt.rstrip('. ')}. {workflows.REF_SUFFIX}"
        ctx.log(f"  prompt: {prompt[:160]}")
        return {"prompt": prompt, "historial": _h(s, "mejorar_prompt", llm=ctx.brain.proveedor, prompt=prompt)}

    def generar_referencia(s: Estado) -> Estado:
        n = s["intentos_ref"] + 1
        dst = D_REF / s["nombre"] / f"ref_{n}.png"
        src = Path(s["entrada"])
        if s["modo"] == "imagen" and not cfg["referencia"]["pulir_imagen_entrada"]:
            Comfy.copy_to(src, dst.with_suffix(src.suffix))
            return {"referencia": str(dst.with_suffix(src.suffix)), "intentos_ref": n,
                    "historial": _h(s, "generar_referencia", accion="usar_original")}
        ctx.log(f"  referencia intento {n} (semilla {s['semilla_ref']})")
        ctx.mem.liberar()  # memoria unificada: un LLM grande cargado tumba ComfyUI
        ctx.comfy.ensure_running()
        if s["modo"] == "imagen":
            up = ctx.comfy.upload_image(src)
            prompt = workflows.EDIT_PROMPT + (" " + s["prompt"] if s.get("prompt") else "")
            wf = workflows.flux_reference(cfg, prompt, s["semilla_ref"], f"pipeline3d/{s['nombre']}_ref", up)
        else:
            wf = workflows.flux_reference(cfg, s["prompt"], s["semilla_ref"], f"pipeline3d/{s['nombre']}_ref")
        try:
            out = ctx.comfy.run(wf, cfg["comfyui"]["timeout_referencia_s"])
            imgs = ctx.comfy.collect(out, (".png",))
            if not imgs:
                raise ComfyError("FLUX no devolvio imagen")
        except ComfyError as e:
            ctx.log(f"  ERROR referencia: {str(e)[:300]}")
            return {"referencia": "", "intentos_ref": n, "problemas": [f"fallo de ComfyUI: {str(e)[:300]}"],
                    "historial": _h(s, "generar_referencia", intento=n, error=str(e)[:500])}
        Comfy.copy_to(imgs[-1], dst)
        return {"referencia": str(dst), "intentos_ref": n, "historial": _h(s, "generar_referencia", intento=n, archivo=str(dst))}

    def revisar_referencia(s: Estado) -> Estado:
        if not s.get("referencia"):  # ComfyUI fallo: reintentar o abandonar
            quedan = s["intentos_ref"] <= ag["max_reintentos_referencia"]
            sig = "generar_referencia" if quedan else "finalizar"
            ctx.log(f"  revision referencia: sin imagen -> {sig}")
            upd: Estado = {"siguiente": sig, "historial": _h(s, "revisar_referencia", problemas=s.get("problemas"), decision=sig)}
            if sig == "finalizar":
                upd.update(estado_final="error", error="no se pudo generar la referencia")
            return upd
        ref = Path(s["referencia"])
        problemas, stats = check_reference(ref)
        veredicto = ctx.brain.revisar_referencia(ref, s["objetivo"], problemas)
        ajuste = ""
        if veredicto is not None:
            ok = bool(veredicto.get("ok")) and len(problemas) <= 1
            problemas = problemas + [p for p in veredicto.get("problemas", []) if p not in problemas]
            ajuste = veredicto.get("ajuste_prompt") or ""
        else:
            ok = not problemas
        quedan = s["intentos_ref"] <= ag["max_reintentos_referencia"]
        if ok:
            sig = "generar_3d"
        elif quedan:
            sig = "generar_referencia"
        else:
            sig = "generar_3d"  # mejor esfuerzo: seguimos y lo anotamos
        ctx.log(f"  revision referencia: {'OK' if ok else 'FALLA'} {problemas} -> {sig}")
        upd: Estado = {"problemas": problemas, "siguiente": sig,
                       "historial": _h(s, "revisar_referencia", ok=ok, reglas=stats, problemas=problemas,
                                       llm=veredicto, decision=sig)}
        if sig == "generar_referencia":
            extra = ajuste or _ajuste_por_reglas(problemas)
            base = s.get("prompt") or ""
            upd["prompt"] = f"{base} {extra}".strip() if extra else base
            upd["semilla_ref"] = s["semilla_ref"] + 1
        return upd

    def generar_3d(s: Estado) -> Estado:
        n = s["intentos_3d"] + 1
        motor = s["motor"]
        ctx.log(f"  3D intento {n} con {motor} (semilla {s['semilla_3d']})")
        ctx.mem.liberar()
        ctx.comfy.ensure_running()
        ctx.comfy.free_memory()
        up = ctx.comfy.upload_image(Path(s["referencia"]))
        prefix = f"pipeline3d/{s['nombre']}_{motor}_{n}"
        wf = (workflows.trellis_textured if motor == "trellis" else workflows.hunyuan_shape)(cfg, up, s["semilla_3d"], prefix)
        t0 = time.time()
        try:
            out = ctx.comfy.run(wf, cfg["comfyui"]["timeout_3d_s"])
        except ComfyError as e:
            ctx.log(f"  ERROR 3D: {e}")
            return {"intentos_3d": n, "malla_bruta": "", "problemas": [f"fallo de ComfyUI: {str(e)[:300]}"],
                    "historial": _h(s, "generar_3d", intento=n, motor=motor, error=str(e)[:500])}
        finally:
            ctx.comfy.free_memory()
        glbs = ctx.comfy.collect(out, (".glb",))
        if not glbs:
            return {"intentos_3d": n, "malla_bruta": "", "problemas": ["ComfyUI no devolvio GLB"],
                    "historial": _h(s, "generar_3d", intento=n, motor=motor, error="sin glb")}
        dst = Comfy.copy_to(glbs[-1], D_RAW / f"{s['nombre']}_{motor}_{n}.glb")
        ctx.log(f"  malla bruta: {dst.name} ({time.time() - t0:.0f}s)")
        return {"intentos_3d": n, "malla_bruta": str(dst),
                "historial": _h(s, "generar_3d", intento=n, motor=motor, segundos=round(time.time() - t0), archivo=str(dst))}

    def revisar_3d(s: Estado) -> Estado:
        if not s.get("malla_bruta"):
            problemas, stats = s.get("problemas", []), {}
        else:
            problemas, stats = check_mesh(Path(s["malla_bruta"]), {**cfg, "motor_3d": s["motor"]})
        quedan = s["intentos_3d"] <= ag["max_reintentos_3d"]
        upd: Estado = {"stats_malla": stats, "problemas": problemas}
        if not problemas:
            sig = "limpiar_blender"
        elif quedan:
            sig = "generar_3d"
            upd["semilla_3d"] = s["semilla_3d"] + 7
            # si TRELLIS se cae por error (no por calidad), probar Hunyuan como plan B
            if not s.get("malla_bruta") and s["motor"] == "trellis":
                upd["motor"] = "hunyuan"
        elif s.get("malla_bruta"):
            sig = "limpiar_blender"  # mejor esfuerzo
        else:
            sig = "finalizar"
            upd["estado_final"] = "error"
            upd["error"] = "no se pudo generar la malla 3D"
        ctx.log(f"  revision malla: {stats} problemas={problemas} -> {sig}"
                + (f" (cambio a {upd['motor']})" if "motor" in upd else ""))
        upd["siguiente"] = sig
        upd["historial"] = _h(s, "revisar_3d", stats=stats, problemas=problemas, decision=sig, motor=upd.get("motor", s["motor"]))
        return upd

    def limpiar_blender(s: Estado) -> Estado:
        b = cfg["blender"]
        out_dir = D_OUT / s["nombre"]
        if out_dir.exists():  # vaciar sin borrar la carpeta (puede estar abierta en el Explorador)
            for child in out_dir.iterdir():
                try:
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                except OSError:
                    out_dir = D_OUT / f"{s['nombre']}_{dt.datetime.now():%H%M%S}"  # archivo en uso: otra carpeta
                    ctx.log(f"  aviso: {child.name} esta en uso; exporto en {out_dir.name}")
                    break
        cmd = [b["exe"], "-b", "--factory-startup", "-P", str(ROOT / "scripts" / "blender_cleanup.py"), "--",
               s["malla_bruta"], str(out_dir), s["nombre"], str(cfg["unreal"]["altura_cm"]),
               str(cfg["mid_poly"]["triangulos_max"]),
               "1" if cfg["unreal"]["exportar_fbx"] else "0", "1" if cfg["unreal"]["exportar_glb"] else "0",
               str(cfg["mid_poly"].get("angulo_aristas_duras", 35))]
        ctx.log("  Blender: limpieza y exportacion")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=b["timeout_s"])
        (D_LOG / f"blender_{s['nombre']}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        stats_file = out_dir / "stats.json"
        if r.returncode != 0 or not stats_file.exists():
            return {"stats_final": {}, "problemas": ["Blender fallo; ver logs"],
                    "historial": _h(s, "limpiar_blender", error=r.stderr[-800:])}
        st = json.loads(stats_file.read_text(encoding="utf-8"))
        ctx.log(f"  exportado: {st['triangulos']} tris, {st['dimensiones_cm']} cm")
        return {"stats_final": st, "carpeta_salida": str(out_dir), "historial": _h(s, "limpiar_blender", stats=st)}

    def revisar_final(s: Estado) -> Estado:
        st = s.get("stats_final") or {}
        mp = cfg["mid_poly"]
        problemas = []
        if not st:
            problemas.append("no hay exportacion")
        else:
            if st["triangulos"] > mp["triangulos_max"]:
                problemas.append(f"{st['triangulos']} tris > max {mp['triangulos_max']}")
            if not st.get("uv"):
                problemas.append("sin UVs")
        veredicto = None
        if st.get("archivos", {}).get("render"):
            veredicto = ctx.brain.revisar_3d(Path(s["referencia"]), Path(st["archivos"]["render"]),
                                             s["objetivo"], {**(s.get("stats_malla") or {}), **st})
        accion = (veredicto or {}).get("accion", "aceptar")
        if veredicto and (not veredicto.get("ok", True) or accion != "aceptar"):
            problemas += [p for p in veredicto.get("problemas", []) if p not in problemas]
        sig, upd = "finalizar", {}
        if accion == "reintentar_3d" and s["intentos_3d"] <= ag["max_reintentos_3d"]:
            sig, upd = "generar_3d", {"semilla_3d": s["semilla_3d"] + 7}
        elif accion == "regenerar_referencia" and s["intentos_ref"] <= ag["max_reintentos_referencia"]:
            sig, upd = "generar_referencia", {"semilla_ref": s["semilla_ref"] + 1}
        if sig == "finalizar":
            upd["estado_final"] = "ok" if not problemas else "con_avisos"
        ctx.log(f"  revision final: accion={accion} problemas={problemas} -> {sig}")
        return {**upd, "problemas": problemas, "siguiente": sig,
                "historial": _h(s, "revisar_final", llm=veredicto, problemas=problemas, decision=sig)}

    def finalizar(s: Estado) -> Estado:
        out_dir = Path(s.get("carpeta_salida") or D_OUT / s["nombre"])
        out_dir.mkdir(parents=True, exist_ok=True)
        informe = {k: s.get(k) for k in ("nombre", "modo", "objetivo", "prompt", "referencia", "motor",
                                         "malla_bruta", "stats_malla", "stats_final", "problemas",
                                         "estado_final", "error", "intentos_ref", "intentos_3d")}
        informe["llm"] = ctx.brain.proveedor
        informe["historial"] = s.get("historial")
        (out_dir / "informe.json").write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
        if s.get("referencia") and Path(s["referencia"]).exists():
            shutil.copy2(s["referencia"], out_dir / ("referencia" + Path(s["referencia"]).suffix))
        if s.get("estado_final") != "error":  # si fallo, la entrada se queda para reintentar
            _mover_procesado(Path(s["entrada"]))
        ctx.log(f"== {s['nombre']}: {s.get('estado_final', 'ok').upper()} -> {out_dir}")
        return {"historial": _h(s, "finalizar", estado=s.get("estado_final"))}

    g = StateGraph(Estado)
    for fn in (preparar, mejorar_prompt, generar_referencia, revisar_referencia, generar_3d, revisar_3d,
               limpiar_blender, revisar_final, finalizar):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "preparar")
    g.add_conditional_edges("preparar", _tras_preparar, ["mejorar_prompt", "generar_referencia", "revisar_3d"])
    g.add_edge("mejorar_prompt", "generar_referencia")
    g.add_edge("generar_referencia", "revisar_referencia")
    g.add_conditional_edges("revisar_referencia", lambda s: s["siguiente"], ["generar_referencia", "generar_3d", "finalizar"])
    g.add_edge("generar_3d", "revisar_3d")
    g.add_conditional_edges("revisar_3d", lambda s: s["siguiente"], ["generar_3d", "limpiar_blender", "finalizar"])
    g.add_edge("limpiar_blender", "revisar_final")
    g.add_conditional_edges("revisar_final", lambda s: s["siguiente"], ["generar_3d", "generar_referencia", "finalizar"])
    g.add_edge("finalizar", END)
    return g.compile()


def _tras_preparar(s: Estado) -> str:
    if s.get("malla_bruta") and s.get("referencia"):  # --malla: retomar desde una malla ya generada
        return "revisar_3d"
    return "mejorar_prompt" if s["modo"] == "texto" else "generar_referencia"


def _ajuste_por_reglas(problemas: list[str]) -> str:
    t = " ".join(problemas)
    extras = []
    if "cortado" in t or "bordes" in t or "llena" in t:
        extras.append("zoomed out, generous empty margin around the whole object")
    if "fondo" in t:
        extras.append("seamless plain white background")
    if "centrado" in t:
        extras.append("object perfectly centered")
    if "pequeno" in t:
        extras.append("object fills about half of the frame")
    return ", ".join(extras)


def _mover_procesado(p: Path) -> None:
    D_DONE.mkdir(exist_ok=True)
    stamp = f"{dt.datetime.now():%Y%m%d_%H%M%S}"
    for f in [p, p.with_suffix(".txt")] if p.suffix.lower() in IMG_EXT else [p]:
        if f.exists():
            shutil.move(str(f), str(D_DONE / f"{stamp}_{f.name}"))


def pendientes() -> list[Path]:
    files = []
    imgs = {f.stem for f in (D_IN / "imagenes").glob("*") if f.suffix.lower() in IMG_EXT}
    for f in sorted((D_IN / "imagenes").glob("*")):
        if f.suffix.lower() in IMG_EXT:
            files.append(f)
    for f in sorted((D_IN / "textos").glob("*")):
        if f.suffix.lower() in TXT_EXT:
            files.append(f)
    # ignorar archivos que se estan copiando todavia (modificados hace < 3 s)
    files = [f for f in files if time.time() - f.stat().st_mtime > 3]
    # .txt al lado de una imagen = descripcion de esa imagen, no un trabajo aparte
    return [f for f in files if not (f.parent.name == "imagenes" and f.stem in imgs and f.suffix.lower() in TXT_EXT)]


def procesar(ctx: Ctx, app, f: Path, motor: str | None, extra: dict | None = None) -> dict:
    try:
        return app.invoke({"entrada": str(f), "motor": motor or "", **(extra or {})}, {"recursion_limit": 60})
    except Exception as e:
        ctx.log(f"ERROR procesando {f.name}: {e}\n{traceback.format_exc()}")
        return {"estado_final": "error", "error": str(e)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo")
    ap.add_argument("--llm", choices=["claude", "lmstudio", "ninguno"])
    ap.add_argument("--motor", choices=["trellis", "hunyuan"])
    ap.add_argument("--vigilar", action="store_true")
    ap.add_argument("--oculto", action="store_true", help="sin ventanas (para el vigilante en segundo plano)")
    ap.add_argument("--grafo", action="store_true")
    ap.add_argument("--malla", help="retomar desde un GLB ya generado (requiere --referencia y --archivo)")
    ap.add_argument("--referencia", help="imagen de referencia usada para --malla")
    a = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if a.llm:
        cfg["llm"]["proveedor"] = a.llm
    if a.oculto:
        cfg["comfyui"]["oculto"] = True
    ctx = Ctx(cfg)
    app = build_graph(ctx)

    if a.grafo:
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "grafo.md").write_text("```mermaid\n" + app.get_graph().draw_mermaid() + "\n```\n", encoding="utf-8")
        print("Guardado docs/grafo.md")
        return 0

    ctx.log(f"Pipeline3D | cerebro: {cfg['llm']['proveedor']} | motor: {a.motor or cfg['motor_3d']}")
    try:
        return _run(a, ctx, app)
    finally:
        ctx.mem.restaurar()


def _run(a, ctx: Ctx, app) -> int:
    if a.archivo:
        p = Path(a.archivo)
        if not p.is_absolute():
            cand = [D_IN / "imagenes" / p, D_IN / "textos" / p, Path.cwd() / p]
            p = next((c for c in cand if c.exists()), p)
        extra = {"malla_bruta": str(Path(a.malla).resolve()), "referencia": str(Path(a.referencia).resolve())} if a.malla else None
        r = procesar(ctx, app, p, a.motor, extra)
        return 0 if r.get("estado_final") != "error" else 1

    fallidos: dict[str, float] = {}  # en modo vigilar, no reintentar en bucle lo que ya fallo
    while True:
        trabajos = [f for f in pendientes() if fallidos.get(str(f)) != f.stat().st_mtime]
        if not trabajos and not a.vigilar:
            ctx.log("No hay nada en 01_entrada/imagenes ni 01_entrada/textos.")
            return 0
        for f in trabajos:
            r = procesar(ctx, app, f, a.motor)
            if r.get("estado_final") == "error" and f.exists():
                fallidos[str(f)] = f.stat().st_mtime
                ctx.log(f"  {f.name} fallo; se queda en 01_entrada (vuelve a guardarlo para reintentar)")
        if trabajos and a.vigilar:
            ctx.mem.restaurar()  # devolver LM Studio a su estado mientras no hay trabajo
        if not a.vigilar:
            return 0
        time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
