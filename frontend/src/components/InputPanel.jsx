import { useRef, useState } from "react";
import { UploadCloud, Link2, X, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { TID } from "@/lib/testIds";
import { fileToBase64 } from "@/lib/api";

const MODELS = [
  { key: "gemini-3-flash-preview", label: "Gemini 3 Flash", tag: "GEM" },
  { key: "claude-sonnet-4-6", label: "Claude Sonnet 4.6", tag: "CLD" },
];

const REGIONS = [
  { code: "IN", label: "India" },
  { code: "US", label: "United States" },
  { code: "UK", label: "United Kingdom" },
  { code: "GLOBAL", label: "Global" },
];

const PROVIDERS = [
  { key: "mock", label: "Mock (No key)", tid: TID.providerMock },
  { key: "serpapi", label: "SerpAPI", tid: TID.providerSerpapi },
  { key: "serper", label: "Serper.dev", tid: TID.providerSerper },
  { key: "tavily", label: "Tavily", tid: TID.providerTavily },
];

const BYTES_PER_KB = 1024;
const MAX_UPLOAD_MB = 60;
const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * BYTES_PER_KB * BYTES_PER_KB;

const KEY_STATUS_FLAG = {
  mock: null,
  serpapi: "serpapi_set",
  serper: "serper_set",
  tavily: "tavily_set",
};

export default function InputPanel({ config, setConfig, running, onSubmit, keyStatus }) {
  const [url, setUrl] = useState("");
  const [file, setFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef(null);

  const setC = (patch) => setConfig((c) => ({ ...c, ...patch }));

  const providerHasKey = (p) => {
    if (p === "mock") return true;
    const flag = KEY_STATUS_FLAG[p];
    return flag ? !!keyStatus[flag] : false;
  };

  const submitUrl = () => {
    if (!url.trim()) {
      toast.error("Paste a URL first");
      return;
    }
    onSubmit({ url: url.trim() });
  };

  const submitFile = async () => {
    if (!file) {
      toast.error("Choose a file first");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      toast.error("File too large", { description: `Max ${MAX_UPLOAD_MB}MB` });
      return;
    }
    const b64 = await fileToBase64(file);
    onSubmit({ file_b64: b64, mime_type: file.type || "image/jpeg" });
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer.files?.[0]) setFile(e.dataTransfer.files[0]);
  };

  return (
    <div className="space-y-6">
      {/* URL input */}
      <div>
        <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mb-2 block">
          Source URL — YouTube, Shorts, Reel, image
        </label>
        <div className="flex gap-0">
          <div className="flex-1 flex items-center border border-zinc-800 focus-within:border-cyan-500 bg-zinc-950">
            <Link2 className="w-4 h-4 text-zinc-500 ml-3" />
            <input
              data-testid={TID.urlInput}
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://youtube.com/watch?v=... or https://example.com/img.jpg"
              className="flex-1 bg-transparent outline-none px-3 py-2.5 text-sm font-mono placeholder:text-zinc-600"
              disabled={running}
            />
          </div>
          <button
            data-testid={TID.urlAnalyzeBtn}
            onClick={submitUrl}
            disabled={running}
            className="border border-l-0 border-zinc-800 bg-cyan-500 text-zinc-950 hover:bg-cyan-400 disabled:bg-zinc-800 disabled:text-zinc-500 font-heading font-bold uppercase text-xs tracking-widest px-4 min-w-[110px] flex items-center justify-center gap-2 transition-colors"
          >
            {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : "Analyze"}
          </button>
        </div>
      </div>

      <div className="flex items-center gap-3 text-[10px] font-mono uppercase tracking-widest text-zinc-600">
        <div className="flex-1 h-px bg-zinc-800" />
        <span>OR</span>
        <div className="flex-1 h-px bg-zinc-800" />
      </div>

      {/* Upload */}
      <div>
        <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mb-2 block">
          Upload image or video
        </label>
        <div
          data-testid={TID.uploadDropzone}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          onClick={() => fileRef.current?.click()}
          className={`border border-dashed p-6 text-center cursor-pointer transition-colors ${
            dragOver ? "border-cyan-500 bg-cyan-950/20" : "border-zinc-700 bg-zinc-900/40 hover:border-zinc-500"
          }`}
        >
          <UploadCloud className="w-6 h-6 mx-auto text-zinc-500 mb-2" />
          {file ? (
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-mono text-cyan-400 truncate">{file.name}</span>
              <button
                data-testid={TID.clearFile}
                onClick={(e) => { e.stopPropagation(); setFile(null); }}
                className="text-zinc-500 hover:text-rose-400"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <>
              <p className="text-xs font-mono text-zinc-400">DRAG or CLICK to upload</p>
              <p className="text-[10px] font-mono text-zinc-600 mt-1">jpg · png · webp · mp4 · webm  (max 60MB)</p>
            </>
          )}
          <input
            data-testid={TID.fileInput}
            ref={fileRef}
            type="file"
            accept="image/*,video/*"
            hidden
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </div>
        {file && (
          <button
            data-testid={TID.fileAnalyzeBtn}
            onClick={submitFile}
            disabled={running}
            className="mt-3 w-full border border-cyan-500 bg-cyan-500 text-zinc-950 hover:bg-cyan-400 disabled:bg-zinc-800 disabled:text-zinc-500 font-heading font-bold uppercase text-xs tracking-widest py-2.5 flex items-center justify-center gap-2 transition-colors"
          >
            {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : "Analyze Uploaded File"}
          </button>
        )}
      </div>

      {/* Model */}
      <div>
        <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mb-2 block">
          Vision Model
        </label>
        <div className="grid grid-cols-2 gap-0 border border-zinc-800">
          {MODELS.map((m, i) => {
            const active = config.model_key === m.key;
            return (
              <button
                key={m.key}
                data-testid={m.key === "gemini-3-flash-preview" ? TID.modelGemini : TID.modelClaude}
                onClick={() => setC({ model_key: m.key })}
                className={`py-2 text-xs font-heading font-bold uppercase tracking-wider transition-colors ${
                  active ? "bg-cyan-500 text-zinc-950" : "bg-zinc-950 text-zinc-400 hover:text-zinc-100"
                } ${i === 0 ? "border-r border-zinc-800" : ""}`}
              >
                <span className="font-mono text-[9px] mr-1 opacity-60">{m.tag}</span>{m.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Region */}
      <div>
        <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mb-2 block">
          Region Priority (Shopping)
        </label>
        <select
          data-testid={TID.regionSelect}
          value={config.region}
          onChange={(e) => setC({ region: e.target.value })}
          className="w-full bg-zinc-950 border border-zinc-800 focus:border-cyan-500 outline-none px-3 py-2.5 text-sm font-mono"
        >
          {REGIONS.map((r) => (
            <option key={r.code} value={r.code}>{r.code} — {r.label}</option>
          ))}
        </select>
      </div>

      {/* Confidence slider */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500">
            Confidence Threshold
          </label>
          <span data-testid={TID.confidenceValue} className="text-xs font-mono text-cyan-400 font-bold">
            {Math.round(config.confidence_threshold * 100)}%
          </span>
        </div>
        <input
          data-testid={TID.confidenceSlider}
          type="range"
          min="0.5"
          max="0.95"
          step="0.01"
          value={config.confidence_threshold}
          onChange={(e) => setC({ confidence_threshold: parseFloat(e.target.value) })}
          className="cr-range"
        />
        <div className="flex justify-between text-[9px] font-mono text-zinc-600 mt-1">
          <span>50%</span>
          <span className="text-zinc-500">Smart default: 75%</span>
          <span>95%</span>
        </div>
      </div>

      {/* Search provider */}
      <div>
        <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mb-2 block">
          Search Provider
        </label>
        <div className="grid grid-cols-2 gap-0 border border-zinc-800">
          {PROVIDERS.map((p, i) => {
            const active = config.search_provider === p.key;
            const has = providerHasKey(p.key);
            return (
              <button
                key={p.key}
                data-testid={p.tid}
                onClick={() => setC({ search_provider: p.key })}
                className={`py-2 px-2 text-[11px] font-heading font-bold uppercase tracking-wider transition-colors flex items-center justify-center gap-1.5 ${
                  active ? "bg-cyan-500 text-zinc-950" : "bg-zinc-950 text-zinc-400 hover:text-zinc-100"
                } ${i % 2 === 0 ? "border-r border-zinc-800" : ""} ${i < 2 ? "border-b border-zinc-800" : ""}`}
              >
                {p.label}
                {p.key !== "mock" && (
                  <span className={`w-1.5 h-1.5 rounded-full ${has ? "bg-emerald-400" : "bg-zinc-600"}`} />
                )}
              </button>
            );
          })}
        </div>
        {config.search_provider !== "mock" && !providerHasKey(config.search_provider) && (
          <p className="mt-2 text-[10px] font-mono text-amber-400/80">
            ⚠ No API key set. Add one in Settings, or the app will fall back to mock links.
          </p>
        )}
      </div>
    </div>
  );
}
