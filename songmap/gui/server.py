"""SongMap Studio server (docs/GUI.md §5, §7): FastAPI over the engine, serving the built web app.

    songmap gui [song.sm] [--port 8765] [--no-browser]

Every path the API accepts is repo-relative and must stay inside the repo.
"""
from __future__ import annotations

import io
import os
import re
import threading
import webbrowser

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import new_song as new_song_mod
from . import project as project_mod
from .project import ROOT, SONG_EXTS, Project, list_files

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app = FastAPI(title="SongMap Studio")
from .lab_api import router as lab_router
app.include_router(lab_router)
from .harmony_library_api import router as harmony_router
app.include_router(harmony_router)
_projects: dict[str, Project] = {}
_plock = threading.Lock()


def _abs(rel: str) -> str:
    p = os.path.abspath(os.path.join(ROOT, rel))
    if os.path.commonpath([p, ROOT]) != ROOT:
        raise HTTPException(400, f"path outside the repo: {rel}")
    return p


def project(rel: str) -> Project:
    p = _abs(rel)
    if not p.endswith(SONG_EXTS):
        raise HTTPException(400, f"not a song map: {rel}")
    with _plock:
        if p not in _projects:
            if not os.path.isfile(p):
                raise HTTPException(404, f"no such song: {rel}")
            _projects[p] = Project.open(p)
        return _projects[p]


# ---------------------------------------------------------------------------------------------- files
@app.get("/api/files")
def files():
    return list_files()


@app.get("/api/project")
def get_project(path: str = Query(...)):
    pr = project(path)
    return {"path": pr.rel, "text": pr.text, "check": pr.check()}


@app.post("/api/check")
def check(path: str = Body(...), text: str = Body(...)):
    return project(path).check(text)


@app.put("/api/project")
def save(path: str = Body(...), text: str = Body(...)):
    pr = project(path)
    pr.save(text)
    return {"path": pr.rel, "saved": True, "check": pr.check()}


@app.get("/api/templates")
def list_templates():
    return new_song_mod.templates()


@app.post("/api/new")
def new_song(path: str = Body(...), text: str = Body(""), template: str = Body(""), title: str = Body(""),
             tempo: str = Body(""), meter: str = Body(""), key: str = Body("")):
    """Create a song from `text` (a copy of another song), a `template` id, or the sketch template, with the
    `song` line's title, tempo, meter and key overridden where given."""
    p = _abs(path)
    if not p.endswith(SONG_EXTS):
        raise HTTPException(400, "a song file ends in .sm or .yaml")
    if os.path.exists(p):
        raise HTTPException(409, f"{path} exists")
    if not text:
        t = new_song_mod.template(template or "01_sketch")
        if t is None:
            raise HTTPException(404, f"no template {template!r}")
        text = t["text"]
    text = new_song_mod.retitle(text, title, tempo, meter, key)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    pr = Project(p, text)
    pr.save(pr.text)
    with _plock:
        _projects[p] = pr
    return {"path": pr.rel, "text": pr.text, "check": pr.check()}


# ---------------------------------------------------------------------------------------------- audio
@app.post("/api/render")
def render(path: str = Body(...), text: str = Body(...), mute: list[str] = Body(default=[]),
           solo: list[str] = Body(default=[])):
    pr = project(path)
    chk = pr.check(text)
    if not chk["ok"]:
        return {"ok": False, "check": chk}
    rd = pr.render(text, tuple(mute), tuple(solo))
    return {"ok": True, "key": rd.key, "seconds": rd.seconds, "elapsed": round(rd.elapsed, 2), "remixed": rd.remixed,
            "audio": f"/api/audio?path={pr.rel}&key={rd.key}", "check": chk, "qa": pr.measure(rd)}


@app.get("/api/audio")
def audio(request: Request, path: str = Query(...), key: str = Query(...)):
    """The WAV, with byte ranges (the browser seeks with them)."""
    rd = project(path).last()
    if not rd or rd.key != key:
        raise HTTPException(404, "render it first")
    data, n = rd.wav, len(rd.wav)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
    rng = request.headers.get("range")
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng or "")
    if not m or (not m.group(1) and not m.group(2)):
        return Response(data, media_type="audio/wav", headers=headers)
    if m.group(1):
        a, b = int(m.group(1)), int(m.group(2)) if m.group(2) else n - 1
    else:                                                  # bytes=-N: the last N bytes
        a, b = max(0, n - int(m.group(2))), n - 1
    if a >= n:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{n}"})
    b = min(b, n - 1)
    return Response(data[a:b + 1], status_code=206, media_type="audio/wav",
                    headers={**headers, "Content-Range": f"bytes {a}-{b}/{n}"})


# ---------------------------------------------------------------------------------------------- edits
@app.post("/api/op")
def op(path: str = Body(...), text: str = Body(...), op: str = Body(...), args: dict = Body(default={})):
    """A GUI edit as a text operation: returns the new text (the client keeps it as its state)."""
    pr = project(path)
    if op == "conductor":
        from ..parse.errors import NotationError, SongError
        from .conductor import edit
        try:
            new = edit(text, pr.path, index=args.get("index"), values=args.get("values"))
        except (ValueError, NotationError, SongError) as e:
            raise HTTPException(400, str(e)) from None
    elif op in ('expression','techniques'):
        from .expression import edit
        from ..parse.errors import SongError
        try:
            new=edit(text,pr.path,index=args.get('index'),part=args.get('part'),
                     control=args.get('control') if op=='expression' else None,
                     points=args.get('points'),techniques=args.get('techniques'))
        except (ValueError,SongError) as e:raise HTTPException(400,str(e)) from None
    elif op == "mix":
        if not pr.path.endswith((".sm", ".sml")):
            raise HTTPException(400, "the mixer edits .sm songs (convert a YAML song with `songmap fmt --to sm`)")
        from .mixer import set_mix
        new = set_mix(text, args["part"], gain_db=args.get("gain_db"), pan=args.get("pan"), sends=args.get("sends"),
                      default_gain=float(args.get("default_gain", 0)))
    elif op == "inserts":
        if not pr.path.endswith((".sm", ".sml")):
            raise HTTPException(400, "the mixer edits .sm songs (convert a YAML song with `songmap fmt --to sm`)")
        from ..mix.inserts import make
        from .mixer import set_inserts
        try:
            for u in args.get("chain") or []:
                make(u)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        new = set_inserts(text, args["part"], args.get("chain") or [])
    elif op == "patch":
        if not pr.path.endswith((".sm", ".sml")):
            raise HTTPException(400, "the wiring editor edits .sm songs (convert a YAML song with `songmap fmt --to sm`)")
        from ..instruments.base import ParamError
        from .rack import set_patch
        try:
            new = set_patch(text, args["name"], args.get("spec"))
        except ParamError as e:
            raise HTTPException(400, str(e)) from None
    elif op == "voice":
        if not pr.path.endswith((".sm", ".sml")):
            raise HTTPException(400, "the rack edits .sm songs (convert a YAML song with `songmap fmt --to sm`)")
        from .rack import set_voice
        try:
            new = set_voice(text, args["part"], use=args.get("use"), params=args.get("params"), piece=args.get("piece"),
                            current_use=args.get("current_use"), clear=bool(args.get("clear")))
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
    elif op in ("bake", "clip", "steps"):
        from ..arrange.expand import expand
        from .clips import bake, set_steps, write_clip
        from .project import parse_text
        try:
            arr = expand(parse_text(text, pr.path))
            i = int(args["index"])
            new = (bake(text, arr, i, args["part"]) if op == "bake"
                   else set_steps(text, arr, i, args["piece"], args["steps"]) if op == "steps"
                   else write_clip(text, arr, i, args["part"], args["notes"]))
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
    else:
        raise HTTPException(400, f"unknown op {op}")
    return {"text": new, "check": pr.check(new)}


@app.post("/api/clip")
def clip(path: str = Body(...), text: str = Body(...), index: int = Body(...), part: str = Body(...)):
    """A part's notes in one section, in beats (the piano roll)."""
    from ..arrange.expand import expand
    from ..parse.errors import NotationError, SongError
    from .clips import section_clip, section_hits
    from .project import parse_text
    pr = project(path)
    try:
        arr = expand(parse_text(text, pr.path))
        c = section_hits(arr, index, part, text) if arr.ensemble.is_kit(part) else section_clip(arr, index, part)
        c["kit"] = arr.ensemble.is_kit(part)
    except (SongError, NotationError, ValueError) as e:
        raise HTTPException(400, getattr(e, "message", None) or str(e)) from None
    c["shared"] = sum(1 for s in arr.song.sections if c["line"] and s.line == c["line"])
    return c


@app.post("/api/teach")
def teach(path: str = Body(...), text: str = Body(...)):
    """The theory teacher's reading of the song (gui/teach.py)."""
    from ..arrange.expand import expand
    from ..parse.errors import NotationError, SongError
    from .project import parse_text
    from .teach import analyze
    pr = project(path)
    try:
        return analyze(expand(parse_text(text, pr.path)))
    except (SongError, NotationError) as e:
        raise HTTPException(400, getattr(e, "message", None) or str(e)) from None


@app.get("/api/catalog")
def get_catalog():
    from .rack import catalog
    return catalog()


@app.post("/api/audition")
def audition(path: str = Body(...), text: str = Body(...), part: str = Body(...), notes: list[dict] = Body(...),
             piece: str | None = Body(None), overrides: dict = Body(default={})):
    """A few notes played by one part's voice (with unsaved knob overrides), as WAV."""
    from ..parse.errors import NotationError, SongError
    from .project import parse_text, wav_bytes
    from .rack import audition as play
    pr = project(path)
    try:
        audio = play(parse_text(text, pr.path), part, notes[:64], piece, overrides)
    except (SongError, NotationError, ValueError) as e:
        raise HTTPException(400, getattr(e, "message", None) or str(e)) from None
    return Response(wav_bytes(audio), media_type="audio/wav", headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------------------------------------- visuals
@app.post("/api/frame")
def frame(path: str = Body(...), text: str = Body(...), t: float = Body(0.0), view: dict = Body(default={})):
    """One video frame at time t, as PNG (the video pane's live preview)."""
    pr = project(path)
    import hashlib
    import json
    key = hashlib.sha1((text + json.dumps(view, sort_keys=True)).encode()).hexdigest()
    rnd = _renderers.get(pr.path)
    if not rnd or rnd[0] != key:
        from ..arrange.expand import expand
        from ..visual.draw import Renderer
        from ..visual.score import score_of
        from .project import parse_text
        song = parse_text(text, pr.path)
        try:
            r = Renderer(score_of(expand(song), view.get("parts")), view=view)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        rnd = _renderers[pr.path] = (key, r)
    buf = io.BytesIO()
    rnd[1].frame(max(0.0, float(t))).save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


_renderers: dict[str, tuple] = {}          # per song: the last (text + view) key and its Renderer (its pages cached)


@app.get("/api/view")
def get_view(path: str = Query(...)):
    """The song's view file (visual/view.py) merged over the default, and whether the file exists."""
    from ..visual import view as view_mod
    pr = project(path)
    raw = view_mod.load(pr.path)
    try:
        return {"view": view_mod.resolve(raw), "saved": raw is not None, "file": os.path.relpath(view_mod.path_for(pr.path), ROOT).replace(os.sep, "/"),
                "default": view_mod.default(), "sizes": view_mod.SIZES}
    except ValueError as e:
        return {"view": view_mod.default(), "saved": raw is not None, "error": str(e), "default": view_mod.default(),
                "sizes": view_mod.SIZES}


@app.put("/api/view")
def put_view(path: str = Body(...), view: dict = Body(...)):
    from ..visual import view as view_mod
    pr = project(path)
    try:
        p = view_mod.save(pr.path, view)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"saved": True, "file": os.path.relpath(p, ROOT).replace(os.sep, "/")}


# ---------------------------------------------------------------------------------------------- export
@app.post("/api/export")
def export(path: str = Body(...), text: str = Body(...), formats: list[str] = Body(...), view: dict = Body(default={})):
    pr = project(path)
    chk = pr.check(text)
    if not chk["ok"]:
        return {"ok": False, "check": chk}
    return {"ok": True, "files": pr.export(formats, text, view)}


@app.get("/api/file")
def get_file(path: str = Query(...)):
    p = _abs(path)
    if not os.path.isfile(p):
        raise HTTPException(404, path)
    return FileResponse(p)


# ---------------------------------------------------------------------------------------------- web app
@app.get("/", response_class=HTMLResponse)
def index():
    idx = os.path.join(STATIC, "index.html")
    if not os.path.exists(idx):
        return HTMLResponse("<h1>SongMap Studio</h1><p>The web app is not built: run "
                            "<code>npm install && npm run build</code> in <code>songmap/gui/web</code>.</p>")
    with open(idx, encoding="utf-8") as f:
        return HTMLResponse(f.read())


if os.path.isdir(os.path.join(STATIC, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC, "assets")), name="assets")


def _warm() -> None:
    """Start the synthesis workers, import the engine and render a short song in the background, so the first
    check and render in the browser don't pay for imports and JIT compilation."""
    try:
        from .. import synth
        synth.start(project_mod.WORKERS)
        from ..render import render
        from .project import parse_text
        render(parse_text(new_song_mod.template("01_sketch")["text"], os.path.join(ROOT, "songs", "_warm.sm")))
    except Exception:                                   # noqa: BLE001  (warming is best-effort)
        pass


def serve(song: str | None = None, port: int = 8765, open_browser: bool = True) -> None:
    import uvicorn
    project_mod.WORKERS = "auto"
    threading.Thread(target=_warm, daemon=True).start()
    url = f"http://127.0.0.1:{port}/" + (f"?song={os.path.relpath(os.path.abspath(song), ROOT).replace(os.sep, '/')}"
                                         if song else "")
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"SongMap Studio on {url}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
