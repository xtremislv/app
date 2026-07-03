import { useEffect, useState, useCallback } from "react";
import { Settings, Zap, ScanLine } from "lucide-react";
import { toast } from "sonner";
import InputPanel from "@/components/InputPanel";
import ResultsPanel from "@/components/ResultsPanel";
import SettingsDialog from "@/components/SettingsDialog";
import HistoryPanel from "@/components/HistoryPanel";
import { analyze, detectRegion, listAnalyses, getAnalysis, getKeySettings } from "@/lib/api";
import { TID } from "@/lib/testIds";

const TOAST_DESC_MAX_LEN = 160;

const DEFAULTS = {
  model_key: "gemini-3-flash-preview",
  region: "IN",
  confidence_threshold: 0.75,
  search_provider: "mock",
  max_frames: 5,
};

export default function Analyzer() {
  const [config, setConfig] = useState(DEFAULTS);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState([]);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [keyStatus, setKeyStatus] = useState({ serpapi_set: false, serper_set: false, tavily_set: false });

  const refreshHistory = useCallback(async () => {
    try {
      const h = await listAnalyses();
      setHistory(h);
    } catch (err) {
      console.warn("Failed to refresh history:", err);
    }
  }, []);

  const refreshKeyStatus = useCallback(async () => {
    try {
      const s = await getKeySettings();
      setKeyStatus(s);
    } catch (err) {
      console.warn("Failed to refresh key settings:", err);
    }
  }, []);

  useEffect(() => {
    (async () => {
      const r = await detectRegion();
      setConfig((c) => ({ ...c, region: r || "GLOBAL" }));
    })();
    refreshHistory();
    refreshKeyStatus();
  }, [refreshHistory, refreshKeyStatus]);

  const runAnalyze = async (payload) => {
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const body = { ...config, ...payload };
      const data = await analyze(body);
      setResult(data);
      toast.success("Analysis complete", { description: `${data.products?.length || 0} products · ${data.sites_software?.length || 0} sites` });
      refreshHistory();
    } catch (e) {
      const msg = e?.response?.data?.detail || e.message || "Analysis failed";
      setError(String(msg));
      toast.error("Analysis failed", { description: String(msg).slice(0, TOAST_DESC_MAX_LEN) });
    } finally {
      setRunning(false);
    }
  };

  const openFromHistory = async (id) => {
    try {
      const d = await getAnalysis(id);
      setResult(d);
      setError(null);
      window.scrollTo({ top: 400, behavior: "smooth" });
    } catch (e) {
      toast.error("Failed to load analysis");
    }
  };

  return (
    <div className="grain min-h-screen bg-zinc-950 text-zinc-100">
      {/* Top bar */}
      <header className="border-b border-zinc-800 bg-zinc-950 sticky top-0 z-40 backdrop-blur-sm">
        <div className="max-w-[1600px] mx-auto flex items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 border border-cyan-500/60 flex items-center justify-center">
              <ScanLine className="w-4 h-4 text-cyan-400" />
            </div>
            <div>
              <h1 data-testid={TID.appTitle} className="font-heading font-black text-lg tracking-tight uppercase">
                Scrape<span className="text-cyan-400">.</span>Lab
              </h1>
              <p className="text-[10px] tracking-[0.24em] font-mono uppercase text-zinc-500">
                Vision · Extract · Match
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden md:inline text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500">
              Region: <span className="text-cyan-400">{config.region}</span> · Model:{" "}
              <span className="text-cyan-400">{config.model_key === "gemini-3-flash-preview" ? "Gemini 3 Flash" : "Claude Sonnet 4.6"}</span>
            </span>
            <button
              data-testid={TID.openSettings}
              onClick={() => setSettingsOpen(true)}
              className="border border-zinc-700 hover:border-cyan-500 hover:text-cyan-400 px-3 py-1.5 text-xs font-mono uppercase tracking-widest flex items-center gap-2 transition-colors"
            >
              <Settings className="w-3.5 h-3.5" /> Settings
            </button>
          </div>
        </div>
      </header>

      {/* Main grid */}
      <main className="max-w-[1600px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-0 border-l border-r border-b border-zinc-800">
        {/* Left – input & config */}
        <section className="lg:col-span-4 border-r border-zinc-800 p-6 min-h-[70vh]">
          <div className="flex items-center gap-2 mb-4">
            <Zap className="w-4 h-4 text-cyan-400" />
            <h2 className="font-heading text-base uppercase tracking-wider font-bold">Input & Config</h2>
          </div>
          <InputPanel
            config={config}
            setConfig={setConfig}
            running={running}
            onSubmit={runAnalyze}
            keyStatus={keyStatus}
          />
          {error && (
            <div data-testid={TID.errorAlert} className="mt-4 border border-rose-800 bg-rose-950/40 text-rose-300 p-3 text-xs font-mono">
              {error}
            </div>
          )}
        </section>

        {/* Right – results / status */}
        <section className="lg:col-span-8 p-0">
          <ResultsPanel result={result} running={running} />
        </section>
      </main>

      {/* History */}
      <section className="max-w-[1600px] mx-auto border-l border-r border-b border-zinc-800 p-6">
        <HistoryPanel items={history} onOpen={openFromHistory} onRefresh={refreshHistory} />
      </section>

      <footer className="max-w-[1600px] mx-auto px-6 py-6 text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-600">
        <span className="text-zinc-500">scrape.lab</span> · content intelligence utility · powered by emergent
      </footer>

      <SettingsDialog
        open={settingsOpen}
        onOpenChange={setSettingsOpen}
        keyStatus={keyStatus}
        refresh={refreshKeyStatus}
      />
    </div>
  );
}
