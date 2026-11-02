// New song / Save as (docs/GUI.md §5): start from a template or a copy of the open song, give it a title, a
// place under songs/, and its own tempo, meter and key. The server rewrites the `song` line (songmap/gui/new_song.py).
import { useEffect, useMemo, useState } from "react";
import { api, type Files, type Template } from "./api";

const COPY = "__copy__";
const NEW_DIR = "__new__";
const SONG_LINE = /^\s*song\s+"([^"]*)"\s+(\S+)\s+(\S+)\s+("[^"]*"|\S+)(.*)$/m;
const slug = (s: string) => s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "untitled";

function head(text: string) {
  const m = SONG_LINE.exec(text);
  if (!m) return null;
  const fps = /\bfps=(\d+(?:\.\d+)?)/.exec(m[5]);
  return { title: m[1], tempo: m[2], meter: m[3], key: m[4].replace(/"/g, ""), fps: fps ? Number(fps[1]) : 30 };
}

export function NewSong({ files, current, text, dirty, saveAs, onClose, onCreated }: {
  files: Files | null; current: string | null; text: string; dirty: boolean; saveAs: boolean;
  onClose: () => void; onCreated: (path: string) => Promise<void>;
}) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [source, setSource] = useState(saveAs && current ? COPY : "01_sketch");
  const [title, setTitle] = useState("");
  const [dir, setDir] = useState("songs/sketches");
  const [newDir, setNewDir] = useState("");
  const [name, setName] = useState("");
  const [nameEdited, setNameEdited] = useState(false);
  const [tempo, setTempo] = useState("");
  const [meter, setMeter] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => { api.templates().then(setTemplates).catch((e) => setError(String(e))); }, []);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);

  const copyHead = useMemo(() => (current ? head(text) : null), [current, text]);
  const ext = source === COPY && current?.endsWith(".yaml") ? ".yaml" : ".sm";
  // the source's own header fills the fields each time the source changes; the title becomes "<title> copy"
  useEffect(() => {
    const h = source === COPY ? copyHead : head(templates.find((t) => t.id === source)?.text ?? "");
    if (!h && source !== COPY) return;
    setTempo(h?.tempo ?? ""); setMeter(h?.meter ?? ""); setKey(h?.key ?? "");
    setTitle((t) => (source === COPY && h ? `${h.title} copy` : t && !/ copy$/.test(t) ? t : "Untitled"));
    if (source === COPY && current) {
      const parts = current.split("/");
      if (parts[0] === "songs" && parts.length > 1) setDir(parts.slice(0, -1).join("/"));
    }
  }, [source, templates, copyHead, current]);
  useEffect(() => { if (!nameEdited) setName(slug(title)); }, [title, nameEdited]);

  const dirs = useMemo(() => {
    const s = new Set(["songs", "songs/sketches"]);
    for (const f of files?.songs ?? []) {
      const parts = f.split("/");
      for (let i = 2; i < parts.length; i++) s.add(parts.slice(0, i).join("/"));
    }
    return [...s].sort();
  }, [files]);
  const folder = dir === NEW_DIR ? `songs/${newDir.trim().replace(/^songs\/?/, "").replace(/^\/+|\/+$/g, "")}`.replace(/\/$/, "") : dir;
  const path = `${folder}/${(name.trim() || "untitled").replace(/\.(sm|yaml)$/, "")}${ext}`;
  const exists = Object.values(files ?? {}).some((l) => l.includes(path));
  const src = source === COPY ? copyHead : head(templates.find((t) => t.id === source)?.text ?? "");
  const fps = src?.fps ?? 30;
  const t = Number(tempo);
  // only a tempo you change gets the frame note: the source's own tempo was chosen already
  const offGrid = t > 0 && tempo !== src?.tempo && Math.abs((60 * fps) / t - Math.round((60 * fps) / t)) > 1e-9;
  const badMeter = meter !== "" && !/^\d+\/\d+$/.test(meter);
  const ok = !busy && !exists && !badMeter && !(tempo && !(t > 0)) && !(dir === NEW_DIR && !newDir.trim())
    && (source === COPY ? !!current : templates.some((x) => x.id === source));

  const submit = async () => {
    if (!ok) return;
    setBusy(true); setError("");
    try {
      const r = await api.newSong({ path, title, tempo, meter, key, ...(source === COPY ? { text } : { template: source }) });
      await onCreated(r.path);
      onClose();
    } catch (e) { setError(String(e)); setBusy(false); }
  };

  return (
    <div className="modal-back" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="modal new-song" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <div className="modal-head">
          <h3>{saveAs ? "Save as a new song" : "New song"}</h3>
          <button type="button" className="ghost icon" title="Close (Esc)" onClick={onClose}>×</button>
        </div>
        <div className="modal-body">
          <div className="label">Start from</div>
          <div className="tpl-grid">
            {current && (
              <button type="button" className={"tpl" + (source === COPY ? " sel" : "")} onClick={() => setSource(COPY)}>
                <b>Copy of the open song</b>
                <span className="muted">{current}{dirty && " · with its unsaved edits"}</span>
                {copyHead && <span className="tpl-facts">{copyHead.tempo} bpm · {copyHead.meter} · {copyHead.key}</span>}
              </button>
            )}
            {templates.map((x) => (
              <button type="button" key={x.id} className={"tpl" + (source === x.id ? " sel" : "")} onClick={() => setSource(x.id)}>
                <b>{x.title}</b>
                <span className="muted">{x.about}</span>
                <span className="tpl-facts">{x.tempo} bpm · {x.meter} · {x.key}</span>
              </button>
            ))}
          </div>

          <div className="ns-fields">
            <label>Title<input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} /></label>
            <label>Tempo<input value={tempo} onChange={(e) => setTempo(e.target.value)} inputMode="decimal" /></label>
            <label>Meter<input value={meter} onChange={(e) => setMeter(e.target.value)} placeholder="4/4" /></label>
            <label>Key<input value={key} onChange={(e) => setKey(e.target.value)} placeholder="C, Am, D dorian" /></label>
          </div>
          <div className="ns-fields">
            <label>Folder
              <select value={dir} onChange={(e) => setDir(e.target.value)}>
                {dirs.map((d) => <option key={d} value={d}>{d}/</option>)}
                <option value={NEW_DIR}>New folder…</option>
              </select>
            </label>
            {dir === NEW_DIR && <label>New folder<input value={newDir} onChange={(e) => setNewDir(e.target.value)} placeholder="my_album" /></label>}
            <label className="grow">File name<input value={name} onChange={(e) => { setName(e.target.value); setNameEdited(true); }} /></label>
          </div>
          <div className="ns-path">
            <code>{path}</code>
            {exists && <span className="bad"> already exists: pick another name</span>}
          </div>
          {badMeter && <div className="ns-note bad">A meter is beats over a note value, like 4/4, 3/4 or 7/8.</div>}
          {offGrid && !badMeter && (
            <div className="ns-note">At {fps} fps a beat of {tempo} bpm lasts {((60 * fps) / t).toFixed(2)} frames, so beats fall between
              video frames. Tempos that divide {60 * fps} (like 60, 72, 75, 90, 100, 120) keep every beat on a frame; fine if the song has no video.</div>
          )}
          {src && key.trim() && key.trim() !== src.key && (
            <div className="ns-note">The chords move from {src.key} to {key.trim()} by scale degree (in a minor key I V vi IV becomes
              i v VI iv), and melodies written as scale degrees follow on their own. A new register or mode can bring new rubs:
              the Teacher tab's ear will point them out.</div>
          )}
          {error && <div className="ns-note bad">{error}</div>}
        </div>
        <div className="modal-foot">
          <span className="muted small">Every song under songs/ is listed in the textbook's Songbook.</span>
          <span className="spacer" />
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={!ok}>{busy ? "Creating…" : saveAs ? "Save as" : "Create"}</button>
        </div>
      </form>
    </div>
  );
}
