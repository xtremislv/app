import { useState } from "react";
import { X, Eye, EyeOff, Check } from "lucide-react";
import { toast } from "sonner";
import { TID } from "@/lib/testIds";
import { setKey } from "@/lib/api";

const PROVIDERS = [
  {
    key: "serpapi",
    label: "SerpAPI",
    hint: "Google Shopping results. Get key at serpapi.com (free tier ~100/mo)",
    input: TID.settingsSerpapiInput,
    save: TID.settingsSaveSerpapi,
    flag: "serpapi_set",
  },
  {
    key: "serper",
    label: "Serper.dev",
    hint: "Fast Google-backed search. Get key at serper.dev (free 2500 credits)",
    input: TID.settingsSerperInput,
    save: TID.settingsSaveSerper,
    flag: "serper_set",
  },
  {
    key: "tavily",
    label: "Tavily",
    hint: "AI-optimized web search. Get key at tavily.com (free tier)",
    input: TID.settingsTavilyInput,
    save: TID.settingsSaveTavily,
    flag: "tavily_set",
  },
];

export default function SettingsDialog({ open, onOpenChange, keyStatus, refresh }) {
  const [reveal, setReveal] = useState({});
  const [values, setValues] = useState({});
  const [saving, setSaving] = useState(null);

  if (!open) return null;

  const doSave = async (provider) => {
    setSaving(provider);
    try {
      await setKey(provider, values[provider] || "");
      toast.success(`${provider} key saved`);
      setValues((v) => ({ ...v, [provider]: "" }));
      await refresh();
    } catch (e) {
      toast.error(`Failed to save ${provider} key`);
    } finally {
      setSaving(null);
    }
  };

  const doClear = async (provider) => {
    setSaving(provider);
    try {
      await setKey(provider, "");
      toast.success(`${provider} key cleared`);
      await refresh();
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => onOpenChange(false)}>
      <div
        className="w-full max-w-2xl border border-zinc-800 bg-zinc-950 max-h-[85vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-zinc-800 p-5">
          <div>
            <h2 className="font-heading font-bold uppercase text-base tracking-widest">Search API Keys</h2>
            <p className="text-[10px] font-mono uppercase tracking-[0.2em] text-zinc-500 mt-1">
              Keys stored server-side · never sent to browser once saved
            </p>
          </div>
          <button
            data-testid={TID.settingsClose}
            onClick={() => onOpenChange(false)}
            className="text-zinc-500 hover:text-zinc-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-5">
          {PROVIDERS.map((p) => {
            const isSet = keyStatus[p.flag];
            return (
              <div key={p.key} className="border border-zinc-800 p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-heading font-bold uppercase text-sm tracking-wider">{p.label}</h3>
                      {isSet ? (
                        <span className="text-[9px] font-mono uppercase text-emerald-400 border border-emerald-500/40 bg-emerald-950/40 px-1.5 py-0.5 flex items-center gap-1">
                          <Check className="w-2.5 h-2.5" /> Configured
                        </span>
                      ) : (
                        <span className="text-[9px] font-mono uppercase text-zinc-500 border border-zinc-700 px-1.5 py-0.5">Not set</span>
                      )}
                    </div>
                    <p className="text-[10px] font-mono text-zinc-500 mt-1">{p.hint}</p>
                  </div>
                </div>
                <div className="flex gap-0 mt-3">
                  <div className="flex-1 flex items-center border border-zinc-800 focus-within:border-cyan-500 bg-zinc-950">
                    <input
                      data-testid={p.input}
                      type={reveal[p.key] ? "text" : "password"}
                      value={values[p.key] || ""}
                      onChange={(e) => setValues((v) => ({ ...v, [p.key]: e.target.value }))}
                      placeholder={isSet ? "•••••••• (replace or clear)" : `Paste ${p.label} key`}
                      className="flex-1 bg-transparent outline-none px-3 py-2 text-sm font-mono placeholder:text-zinc-600"
                    />
                    <button
                      onClick={() => setReveal((r) => ({ ...r, [p.key]: !r[p.key] }))}
                      className="text-zinc-500 hover:text-cyan-400 px-2"
                    >
                      {reveal[p.key] ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <button
                    data-testid={p.save}
                    onClick={() => doSave(p.key)}
                    disabled={saving === p.key || !values[p.key]}
                    className="border border-l-0 border-zinc-800 bg-cyan-500 text-zinc-950 hover:bg-cyan-400 disabled:bg-zinc-800 disabled:text-zinc-600 font-heading font-bold uppercase text-xs tracking-widest px-4 min-w-[90px] transition-colors"
                  >
                    Save
                  </button>
                  {isSet && (
                    <button
                      onClick={() => doClear(p.key)}
                      disabled={saving === p.key}
                      className="ml-2 border border-zinc-700 hover:border-rose-500 hover:text-rose-400 text-zinc-400 px-3 text-[11px] font-mono uppercase tracking-widest"
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>
            );
          })}

          <div className="text-[10px] font-mono text-zinc-600 border-l-2 border-zinc-800 pl-3 leading-relaxed">
            No key? Leave &ldquo;Mock&rdquo; selected as the search provider &mdash; you&apos;ll still get realistic
            region-priority search links (they redirect to real store search results),
            so you can see the pipeline end-to-end before plugging in a paid provider.
          </div>
        </div>
      </div>
    </div>
  );
}
