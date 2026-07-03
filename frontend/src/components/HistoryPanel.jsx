import { Clock, ExternalLink, Youtube, Image as ImageIcon, Film } from "lucide-react";
import { TID } from "@/lib/testIds";

function iconFor(item) {
  if (item.media_kind === "video") {
    if (item.source_ref?.includes("youtu")) return Youtube;
    return Film;
  }
  return ImageIcon;
}

export default function HistoryPanel({ items, onOpen }) {
  return (
    <div>
      <div className="flex items-center gap-2 mb-4">
        <Clock className="w-4 h-4 text-cyan-400" />
        <h2 className="font-heading uppercase text-sm tracking-widest font-bold">Recent Analyses</h2>
        <span className="text-[10px] font-mono text-zinc-500 ml-2">({items.length})</span>
      </div>
      {items.length === 0 ? (
        <div className="border border-dashed border-zinc-800 p-8 text-center text-zinc-600 text-xs font-mono uppercase tracking-widest">
          No analyses yet
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-0 border border-zinc-800">
          {items.map((it, idx) => {
            const Icon = iconFor(it);
            const parts = [
              `${it.products_count} products`,
              it.has_recipe ? "recipe" : null,
              `${it.sites_count} sites`,
            ].filter(Boolean);
            const isBorderRight = (idx + 1) % 3 !== 0;
            return (
              <button
                key={it.id}
                data-testid={TID.historyItem}
                onClick={() => onOpen(it.id)}
                className={`text-left p-4 hover:bg-zinc-900 transition-colors border-b border-zinc-800 ${
                  isBorderRight ? "md:border-r" : ""
                } group`}
              >
                <div className="flex items-start gap-3">
                  <Icon className="w-4 h-4 text-cyan-400 mt-0.5" />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-mono text-zinc-300 truncate group-hover:text-cyan-400">
                      {it.source_ref}
                    </div>
                    <div className="text-[10px] font-mono uppercase tracking-widest text-zinc-500 mt-1">
                      {parts.join(" · ")}
                    </div>
                    <div className="text-[9px] font-mono text-zinc-600 mt-1">
                      {new Date(it.created_at).toLocaleString()} · {it.region} · {it.model_key === "gemini-3-flash-preview" ? "GEM" : "CLD"}
                    </div>
                  </div>
                  <ExternalLink className="w-3 h-3 text-zinc-600 group-hover:text-cyan-400 flex-shrink-0" />
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
