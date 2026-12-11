'use client';

import { useState, useEffect } from 'react';
import { api } from '@/store/useStore';
import { Brain, AlertTriangle, Image as ImageIcon, Users, DollarSign, ShieldAlert, Sparkles, Loader2 } from 'lucide-react';

interface FakeListing { id: number; title: string; price: string; reason: string; owner: string; }
interface SuspiciousUser { id: number; name: string; joined: string; listings: number; }
interface UnusualPrice { id: number; title: string; price: string; avg: string; owner: string; }
interface DuplicateGroup {
  hash: string;
  count: number;
  properties: { id: number; title: string; owner: string }[];
}
interface AIAnalysis { score: number; risk: 'low' | 'medium' | 'high'; reasons: string[]; summary: string; }
type AnalysisState = AIAnalysis | { error: string };

interface AIStats {
  fake_listings: FakeListing[];
  fake_count: number;
  suspicious_users: SuspiciousUser[];
  suspicious_count: number;
  unusual_prices: UnusualPrice[];
  unusual_count: number;
  duplicate_images: DuplicateGroup[];
  duplicate_count: number;
  total_alerts: number;
}

const RISK_STYLES: Record<AIAnalysis['risk'], { label: string; cls: string }> = {
  low: { label: 'Past xavf', cls: 'text-emerald-600 bg-emerald-100 dark:bg-emerald-900/30' },
  medium: { label: "O'rta xavf", cls: 'text-amber-600 bg-amber-100 dark:bg-amber-900/30' },
  high: { label: 'Yuqori xavf', cls: 'text-rose-600 bg-rose-100 dark:bg-rose-900/30' },
};

export default function AIMonitoring() {
  const [stats, setStats] = useState<AIStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [analysis, setAnalysis] = useState<Record<number, AnalysisState>>({});
  const [analyzing, setAnalyzing] = useState<number | null>(null);

  useEffect(() => {
    api.get('/dashboard/ai-monitoring/')
      .then(res => setStats(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const runAnalysis = async (id: number) => {
    setAnalyzing(id);
    try {
      const { data } = await api.post('/dashboard/ai-analyze/', { property_id: id });
      setAnalysis(prev => ({ ...prev, [id]: data as AIAnalysis }));
    } catch (e: unknown) {
      const err = e as { response?: { data?: { error?: string } } };
      const msg = err?.response?.data?.error || "Tahlil qilib bo'lmadi";
      setAnalysis(prev => ({ ...prev, [id]: { error: msg } }));
    } finally {
      setAnalyzing(null);
    }
  };

  if (loading || !stats) {
    return <div className="animate-pulse h-96 bg-slate-200 dark:bg-white/5 rounded-2xl"></div>;
  }

  const renderAnalysis = (id: number) => {
    const a = analysis[id];
    if (!a) return null;
    if ('error' in a) {
      return (
        <div className="mt-2 text-xs text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/20 px-3 py-2 rounded-lg">
          {a.error}
        </div>
      );
    }
    const style = RISK_STYLES[a.risk] ?? RISK_STYLES.low;
    return (
      <div className="mt-2 bg-slate-50 dark:bg-white/5 rounded-lg p-3 border border-slate-200 dark:border-white/10">
        <div className="flex items-center gap-2 mb-1.5">
          <span className={`text-[11px] font-bold px-2 py-0.5 rounded-md ${style.cls}`}>
            {style.label} · {a.score}/100
          </span>
        </div>
        {a.summary && <p className="text-xs text-slate-600 dark:text-slate-300 mb-1">{a.summary}</p>}
        {a.reasons.length > 0 && (
          <ul className="text-xs text-slate-500 list-disc list-inside space-y-0.5">
            {a.reasons.map((r, i) => <li key={i}>{r}</li>)}
          </ul>
        )}
      </div>
    );
  };

  const analyzeButton = (id: number) => (
    <button
      onClick={() => runAnalysis(id)}
      disabled={analyzing === id}
      className="text-xs font-semibold bg-violet-500 hover:bg-violet-600 disabled:opacity-50 text-white px-3 py-1.5 rounded-lg transition-colors flex items-center gap-1.5 ml-auto shrink-0"
    >
      {analyzing === id ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
      AI tahlil
    </button>
  );

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white flex items-center gap-3">
          <Brain className="text-violet-500" /> AI Monitoring Markazi
        </h1>
        <p className="text-sm text-slate-500 mt-1">Avtomatik anomaliyalarni aniqlash tizimi</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { title: "Soxta E'lonlar", count: stats.fake_count, icon: AlertTriangle, color: 'text-rose-500', bg: 'bg-rose-50 dark:bg-rose-500/10' },
          { title: "Shubhali Userlar", count: stats.suspicious_count, icon: Users, color: 'text-amber-500', bg: 'bg-amber-50 dark:bg-amber-500/10' },
          { title: "G'ayrioddiy Narxlar", count: stats.unusual_count, icon: DollarSign, color: 'text-blue-500', bg: 'bg-blue-50 dark:bg-blue-500/10' },
          { title: "Takroriy Rasmlar", count: stats.duplicate_count, icon: ImageIcon, color: 'text-slate-500', bg: 'bg-slate-100 dark:bg-slate-800' },
        ].map((c, i) => (
          <div key={i} className="glass p-5 rounded-2xl flex items-center gap-4 border-l-4" style={{ borderLeftColor: c.color.replace('text-', 'var(--') + ')' }}>
            <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${c.bg} ${c.color}`}>
              <c.icon size={24} />
            </div>
            <div>
              <div className="text-2xl font-black">{c.count}</div>
              <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider">{c.title}</div>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Fake Listings */}
        <div className="glass p-6 rounded-2xl flex flex-col gap-4">
          <h2 className="text-lg font-bold flex items-center gap-2 text-rose-500">
            <AlertTriangle size={20} /> Ehtimoliy Soxta E'lonlar
          </h2>
          <div className="flex flex-col gap-3">
            {stats.fake_listings.length === 0 ? <p className="text-sm text-slate-500">Toza.</p> : stats.fake_listings.map((l, i) => (
              <div key={i} className="bg-slate-50 dark:bg-white/5 p-3 rounded-xl border border-rose-100 dark:border-rose-900">
                <div className="flex justify-between items-center gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-sm truncate">{l.title}</div>
                    <div className="text-xs text-slate-500">Egasi: {l.owner}</div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xs font-bold text-rose-600 bg-rose-100 dark:bg-rose-900/30 px-2 py-1 rounded-md mb-1">{l.reason}</div>
                    <div className="text-xs font-mono">{l.price} UZS</div>
                  </div>
                </div>
                <div className="flex items-center mt-2">
                  {analyzeButton(l.id)}
                </div>
                {renderAnalysis(l.id)}
              </div>
            ))}
          </div>
        </div>

        {/* Unusual Prices */}
        <div className="glass p-6 rounded-2xl flex flex-col gap-4">
          <h2 className="text-lg font-bold flex items-center gap-2 text-blue-500">
            <DollarSign size={20} /> G'ayrioddiy Narxlar
          </h2>
          <div className="flex flex-col gap-3">
            {stats.unusual_prices.length === 0 ? <p className="text-sm text-slate-500">Barchasi joyida.</p> : stats.unusual_prices.map((p, i) => (
              <div key={i} className="bg-slate-50 dark:bg-white/5 p-3 rounded-xl border border-blue-100 dark:border-blue-900">
                <div className="flex justify-between items-center gap-3">
                  <div className="truncate pr-4">
                    <div className="font-semibold text-sm truncate">{p.title}</div>
                    <div className="text-xs text-slate-500">O'rtacha narx: {p.avg} UZS</div>
                  </div>
                  <div className="text-right font-mono font-bold text-blue-600 dark:text-blue-400 shrink-0">
                    {p.price}
                  </div>
                </div>
                <div className="flex items-center mt-2">
                  {analyzeButton(p.id)}
                </div>
                {renderAnalysis(p.id)}
              </div>
            ))}
          </div>
        </div>

        {/* Duplicate Images */}
        <div className="glass p-6 rounded-2xl flex flex-col gap-4 lg:col-span-2">
          <h2 className="text-lg font-bold flex items-center gap-2 text-slate-600 dark:text-slate-300">
            <ImageIcon size={20} /> Takroriy Rasmlar (bir xil rasm bir nechta e'londa)
          </h2>
          <div className="flex flex-col gap-3">
            {stats.duplicate_images.length === 0 ? (
              <p className="text-sm text-slate-500">Takroriy rasmlar topilmadi.</p>
            ) : stats.duplicate_images.map((g, i) => (
              <div key={i} className="bg-slate-50 dark:bg-white/5 p-3 rounded-xl border border-slate-200 dark:border-white/10">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-mono text-slate-400">#{g.hash}</span>
                  <span className="text-xs font-bold text-slate-500 bg-slate-200 dark:bg-slate-700 px-2 py-0.5 rounded-md">
                    {g.count} ta e'lon
                  </span>
                </div>
                <div className="flex flex-col gap-1.5">
                  {g.properties.map((p) => (
                    <div key={p.id} className="flex items-center justify-between text-sm gap-3">
                      <span className="truncate font-medium">{p.title}</span>
                      <span className="text-xs text-slate-500 shrink-0 truncate">{p.owner}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Suspicious Users */}
        <div className="glass p-6 rounded-2xl flex flex-col gap-4 lg:col-span-2">
          <h2 className="text-lg font-bold flex items-center gap-2 text-amber-500">
            <ShieldAlert size={20} /> Shubhali Foydalanuvchilar (Yangi ochilib, ko'p e'lon qo'ygan)
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <th className="pb-3">Ism</th>
                  <th className="pb-3">Qo'shilgan sana</th>
                  <th className="pb-3 text-right">E'lonlar soni</th>
                  <th className="pb-3 text-right">Amal</th>
                </tr>
              </thead>
              <tbody>
                {stats.suspicious_users.length === 0 ? <tr><td colSpan={4} className="py-4 text-slate-500">Toza.</td></tr> : stats.suspicious_users.map((u, i) => (
                  <tr key={i} className="border-b border-slate-100 dark:border-white/5">
                    <td className="py-3 font-medium">{u.name}</td>
                    <td className="py-3 text-slate-500 text-xs">{u.joined}</td>
                    <td className="py-3 text-right font-bold text-amber-600">{u.listings} ta</td>
                    <td className="py-3 text-right">
                      <button className="text-xs font-semibold bg-rose-500 hover:bg-rose-600 text-white px-3 py-1.5 rounded-lg transition-colors">
                        Tekshirish
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
