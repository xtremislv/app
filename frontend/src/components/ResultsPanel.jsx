import { ShoppingBag, ChefHat, Globe, ExternalLink, ImageIcon, Sparkles } from "lucide-react";
import { TID } from "@/lib/testIds";

const CONFIDENCE_HIGH = 85;
const CONFIDENCE_MEDIUM = 65;

function confidenceColor(pct) {
  if (pct >= CONFIDENCE_HIGH) return "bg-emerald-500";
  if (pct >= CONFIDENCE_MEDIUM) return "bg-cyan-500";
  return "bg-amber-500";
}

// Only allow http/https links to protect against javascript:/data: URLs
// returned by third-party search providers or LLM output.
function safeHref(url) {
  if (!url || typeof url !== "string") return null;
  try {
    const u = new URL(url, window.location.origin);
    if (u.protocol === "http:" || u.protocol === "https:") return u.toString();
    return null;
  } catch {
    return null;
  }
}

function StatusBadge({ status }) {
  const map = {
    matched_region: { text: "MATCHED · REGION", cls: "text-emerald-400 border-emerald-500/40 bg-emerald-950/30" },
    matched_global: { text: "MATCHED · GLOBAL", cls: "text-cyan-400 border-cyan-500/40 bg-cyan-950/30" },
    not_found: { text: "NOT FOUND", cls: "text-amber-400 border-amber-500/40 bg-amber-950/30" },
    below_threshold: { text: "BELOW THRESHOLD", cls: "text-zinc-400 border-zinc-700 bg-zinc-900" },
    pending: { text: "PENDING", cls: "text-zinc-400 border-zinc-700 bg-zinc-900" },
  };
  const m = map[status] || map.pending;
  return (
    <span data-testid={TID.productMatchStatus} className={`text-[9px] font-mono uppercase tracking-widest px-1.5 py-0.5 border ${m.cls}`}>
      {m.text}
    </span>
  );
}

function ConfidenceBar({ value }) {
  const pct = Math.round((value || 0) * 100);
  const color = confidenceColor(pct);
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1 bg-zinc-800">
        <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-[10px] font-mono text-cyan-400 w-9 text-right">{pct}%</span>
    </div>
  );
}

function EmptyState({ icon: Icon, label, hint }) {
  return (
    <div className="text-center py-10 text-zinc-600 border border-dashed border-zinc-800">
      <Icon className="w-6 h-6 mx-auto mb-2 opacity-50" />
      <div className="text-xs font-mono uppercase tracking-widest">{label}</div>
      {hint && <div className="text-[10px] mt-1 text-zinc-700">{hint}</div>}
    </div>
  );
}

function ProductsCol({ products }) {
  return (
    <div data-testid={TID.resultsProducts} className="p-5">
      <div className="flex items-center gap-2 mb-4">
        <ShoppingBag className="w-4 h-4 text-cyan-400" />
        <h3 className="font-heading uppercase text-sm tracking-widest font-bold">Products</h3>
        <span className="text-[10px] font-mono text-zinc-500 ml-auto">{products?.length || 0} FOUND</span>
      </div>
      {(!products || products.length === 0) ? (
        <EmptyState icon={ShoppingBag} label="No products" hint="Try a different frame or model" />
      ) : (
        <ul className="space-y-3">
          {products.map((p, i) => (
            <li key={`${p.name}-${i}`} data-testid={TID.productItem} className="border border-zinc-800 p-3 bg-zinc-950">
              <div className="flex items-start justify-between gap-2 mb-1">
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-zinc-100 truncate">{p.name}</div>
                  {p.brand && <div className="text-[10px] font-mono uppercase text-zinc-500 mt-0.5">{p.brand} · {p.category || "—"}</div>}
                </div>
                <StatusBadge status={p.match_status} />
              </div>
              {p.description && <div className="text-xs text-zinc-400 mt-1 line-clamp-2">{p.description}</div>}
              <div className="mt-2"><ConfidenceBar value={p.confidence} /></div>
              {p.links?.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-zinc-800 pt-2">
                  {p.links.slice(0, 4).map((l, li) => {
                    const href = safeHref(l.url);
                    if (!href) return null;
                    return (
                    <a
                      key={`${l.url}-${li}`}
                      data-testid={TID.productLink}
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-2 group text-xs hover:bg-zinc-900 p-1"
                    >
                      <span className="text-[9px] font-mono uppercase text-zinc-500 border border-zinc-800 px-1 py-0.5 min-w-[70px] text-center">
                        {l.source}
                      </span>
                      <span className="flex-1 truncate text-zinc-300 group-hover:text-cyan-400">{l.title}</span>
                      {l.price && <span className="text-cyan-400 font-mono text-[11px]">{l.price}</span>}
                      <ExternalLink className="w-3 h-3 text-zinc-600 group-hover:text-cyan-400" />
                    </a>
                    );
                  })}
                </div>
              )}
              {p.match_status === "below_threshold" && (
                <div className="mt-2 text-[10px] font-mono text-zinc-500">
                  Confidence below threshold — search skipped. Lower slider to include.
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function RecipeCol({ recipe }) {
  return (
    <div data-testid={TID.resultsRecipe} className="p-5 border-l border-r border-zinc-800">
      <div className="flex items-center gap-2 mb-4">
        <ChefHat className="w-4 h-4 text-cyan-400" />
        <h3 className="font-heading uppercase text-sm tracking-widest font-bold">Recipe</h3>
      </div>
      {!recipe ? (
        <EmptyState icon={ChefHat} label="No recipe detected" hint="Non-food content or no clear recipe" />
      ) : (
        <div>
          <div className="text-base font-semibold text-zinc-100">{recipe.title}</div>
          <div className="flex flex-wrap gap-2 mt-2 text-[10px] font-mono uppercase text-zinc-500">
            {recipe.cuisine && <span className="border border-zinc-800 px-1.5 py-0.5">{recipe.cuisine}</span>}
            {recipe.servings && <span className="border border-zinc-800 px-1.5 py-0.5">🍽 {recipe.servings}</span>}
            {recipe.prep_time && <span className="border border-zinc-800 px-1.5 py-0.5">⏱ prep {recipe.prep_time}</span>}
            {recipe.cook_time && <span className="border border-zinc-800 px-1.5 py-0.5">🔥 cook {recipe.cook_time}</span>}
          </div>

          {recipe.ingredients?.length > 0 && (
            <div className="mt-4">
              <div className="text-[10px] font-mono uppercase tracking-widest text-zinc-500 mb-2">Ingredients</div>
              <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-xs">
                {recipe.ingredients.map((ing, k) => (
                  <div key={`${ing.name}-${k}`} className="border-l-2 border-cyan-500/40 pl-2 py-0.5 text-zinc-300">
                    {ing.quantity && <span className="font-mono text-cyan-400 mr-1">{ing.quantity}</span>}
                    {ing.name}
                  </div>
                ))}
              </div>
            </div>
          )}

          {recipe.steps?.length > 0 && (
            <div className="mt-4">
              <div className="text-[10px] font-mono uppercase tracking-widest text-zinc-500 mb-2">Steps</div>
              <ol className="space-y-2">
                {recipe.steps.map((s, k) => (
                  <li key={`step-${k}`} className="border-l border-zinc-800 pl-3 py-1 text-xs text-zinc-300">
                    <span className="font-mono text-cyan-400 mr-2">{String(k + 1).padStart(2, "0")}</span>
                    {s}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {recipe.tags?.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {recipe.tags.map((t, k) => (
                <span key={`${t}-${k}`} className="text-[9px] font-mono uppercase border border-zinc-800 px-1.5 py-0.5 text-zinc-400">#{t}</span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function SitesCol({ sites }) {
  return (
    <div data-testid={TID.resultsSites} className="p-5">
      <div className="flex items-center gap-2 mb-4">
        <Globe className="w-4 h-4 text-cyan-400" />
        <h3 className="font-heading uppercase text-sm tracking-widest font-bold">Sites & Software</h3>
        <span className="text-[10px] font-mono text-zinc-500 ml-auto">{sites?.length || 0} FOUND</span>
      </div>
      {(!sites || sites.length === 0) ? (
        <EmptyState icon={Globe} label="No sites or software mentioned" />
      ) : (
        <ul className="space-y-2">
          {sites.map((s, i) => (
            <li key={`${s.name}-${i}`} data-testid={TID.siteItem} className="border border-zinc-800 p-3 bg-zinc-950">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-zinc-100 truncate">{s.name}</div>
                  <div className="text-[10px] font-mono uppercase text-zinc-500 mt-0.5">{s.kind}</div>
                </div>
                <a
                  data-testid={TID.siteLink}
                  href={safeHref(s.url) || safeHref(s.search_url) || "#"}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-cyan-400 hover:text-cyan-300"
                  title="Open"
                >
                  <ExternalLink className="w-4 h-4" />
                </a>
              </div>
              {s.description && <div className="text-xs text-zinc-400 mt-1 line-clamp-2">{s.description}</div>}
              <div className="mt-2"><ConfidenceBar value={s.confidence} /></div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function ResultsPanel({ result, running }) {
  if (running) {
    return (
      <div className="p-10 flex flex-col items-center justify-center min-h-[60vh] cr-trace">
        <div className="font-mono text-cyan-400 text-2xl mb-2"><span className="cr-spinner" /></div>
        <div className="font-mono uppercase tracking-widest text-xs text-zinc-400">Analyzing frames…</div>
        <div className="font-mono text-[10px] text-zinc-600 mt-2">Downloading media → extracting frames → vision → search</div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="p-10 flex flex-col items-center justify-center min-h-[60vh] text-zinc-600">
        <Sparkles className="w-8 h-8 mb-3 text-zinc-700" />
        <div className="font-heading uppercase text-lg tracking-wider text-zinc-500">Awaiting input</div>
        <div className="font-mono text-[11px] text-zinc-600 mt-2 max-w-md text-center leading-relaxed">
          Paste a YouTube link, drop an image, or upload a video. The pipeline will slice it into frames and extract every product, recipe, and mentioned site.
        </div>
      </div>
    );
  }

  return (
    <div>
      {/* Metadata bar */}
      <div className="flex items-center flex-wrap gap-4 px-5 py-3 border-b border-zinc-800 bg-zinc-900/30 text-[10px] font-mono uppercase tracking-widest text-zinc-500">
        <span><ImageIcon className="inline w-3 h-3 mr-1 text-cyan-400" /> {result.frames_count} frames</span>
        <span>· model <span className="text-cyan-400">{result.model_key}</span></span>
        <span>· region <span className="text-cyan-400">{result.region}</span></span>
        <span>· threshold <span className="text-cyan-400">{Math.round(result.confidence_threshold * 100)}%</span></span>
        <span>· search <span className="text-cyan-400">{result.search_provider}</span></span>
      </div>

      {/* Frames timeline */}
      {result.frames_thumbnails?.length > 0 && (
        <div className="flex gap-1 p-3 border-b border-zinc-800 overflow-x-auto bg-zinc-950">
          {result.frames_thumbnails.map((t, i) => (
            <img
              key={`frame-${i}`}
              data-testid={TID.frameThumb}
              src={t}
              alt={`Frame ${i}`}
              className="h-16 w-auto border border-zinc-800 hover:border-cyan-500 transition-colors flex-shrink-0"
            />
          ))}
        </div>
      )}

      {/* 3-panel results */}
      <div className="grid grid-cols-1 md:grid-cols-3">
        <ProductsCol products={result.products} />
        <RecipeCol recipe={result.recipe} />
        <SitesCol sites={result.sites_software} />
      </div>
    </div>
  );
}
