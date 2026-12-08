'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { useStore, api } from '@/store/useStore';
import { useRouter } from 'next/navigation';
import {
  Key, Brain, Shield, Save, RefreshCw, AlertTriangle,
  Check, Eye, EyeOff, Zap, Languages, Activity, Database, Gauge, ShieldAlert,
  PlayCircle, CheckCircle2, XCircle
} from 'lucide-react';

interface CreditData {
  total_credits: number;
  used_credits: number;
  remaining_credits: number;
  low_credit_threshold: number;
  is_low: boolean;
  is_free_tier?: boolean;
  last_checked: string | null;
  error?: string;
}

const LANG_NAMES: Record<string, string> = {
  uz: "O'zbek (lotin)",
  ru: "Русский",
  en: "English",
};

const DEFAULT_MODELS = [
  { value: 'deepseek/deepseek-chat:free', label: 'DeepSeek Chat (Bepul)', provider: 'OpenRouter' },
  { value: 'google/gemini-2.0-flash-exp:free', label: 'Gemini 2.0 Flash (Bepul)', provider: 'OpenRouter' },
  { value: 'meta-llama/llama-3.1-8b-instruct:free', label: 'Llama 3.1 8B (Bepul)', provider: 'OpenRouter' },
  { value: 'mistralai/mistral-7b-instruct:free', label: 'Mistral 7B (Bepul)', provider: 'OpenRouter' },
  { value: 'qwen/qwen-2-7b-instruct:free', label: 'Qwen 2 7B (Bepul)', provider: 'OpenRouter' },
  { value: 'gpt-4o-mini', label: 'GPT-4o Mini (Pullik)', provider: 'OpenAI' },
];

export default function AISettingsPage() {
  const { user } = useStore();
  const router = useRouter();
  const isSuperAdmin = Boolean(user?.is_super_admin || (user as any)?.is_superuser);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');
  const [showKey, setShowKey] = useState(false);

  // API config
  const [apiKey, setApiKey] = useState('');
  const [apiKeyMasked, setApiKeyMasked] = useState('');
  const [apiKeySet, setApiKeySet] = useState(false);
  const [apiBaseUrl, setApiBaseUrl] = useState('https://openrouter.ai/api/v1');
  const [apiModel, setApiModel] = useState('deepseek/deepseek-chat:free');
  const [isActive, setIsActive] = useState(true);
  const [lowThreshold, setLowThreshold] = useState(1.0);

  // Credits
  const [credits, setCredits] = useState<CreditData | null>(null);
  const [creditsLoading, setCreditsLoading] = useState(false);
  const creditInterval = useRef<ReturnType<typeof setInterval> | null>(null);

  // Calculator texts
  const [calcLang, setCalcLang] = useState('uz');
  const [calcTexts, setCalcTexts] = useState<Record<string, Record<string, string>>>({});
  const [availableLangs, setAvailableLangs] = useState<string[]>(['uz', 'ru', 'en']);
  const [calcSaving, setCalcSaving] = useState(false);
  const [calcSuccess, setCalcSuccess] = useState('');

  // API Test
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    success: boolean;
    message?: string;
    reply?: string;
    error?: string;
    model?: string;
  } | null>(null);

  const fetchConfig = useCallback(async () => {
    try {
      const res = await api.get('/dashboard/ai-config/');
      const d = res.data;
      setApiKeyMasked(d.api_key_masked || '');
      setApiKeySet(Boolean(d.api_key_set));
      setApiBaseUrl(d.api_base_url || 'https://openrouter.ai/api/v1');
      setApiModel(d.api_model || 'deepseek/deepseek-chat:free');
      setIsActive(Boolean(d.is_active));
      setLowThreshold(d.low_credit_threshold ?? 1.0);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchCredits = useCallback(async () => {
    setCreditsLoading(true);
    try {
      const res = await api.get('/dashboard/ai-credits/');
      setCredits(res.data);
    } catch {
      // silent
    } finally {
      setCreditsLoading(false);
    }
  }, []);

  const fetchCalcTexts = useCallback(async () => {
    try {
      const res = await api.get('/dashboard/calculator-texts/');
      setCalcTexts(res.data.all_texts || {});
      setAvailableLangs(res.data.available_langs || ['uz', 'ru', 'en']);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    if (!isSuperAdmin) {
      setLoading(false);
      return;
    }
    fetchConfig();
    fetchCalcTexts();
  }, [user, isSuperAdmin, fetchConfig, fetchCalcTexts]);

  useEffect(() => {
    if (isSuperAdmin && apiKeySet && isActive) {
      fetchCredits();
      creditInterval.current = setInterval(fetchCredits, 30000);
    }
    return () => {
      if (creditInterval.current) clearInterval(creditInterval.current);
    };
  }, [isSuperAdmin, apiKeySet, isActive, fetchCredits]);

  const handleSaveConfig = async () => {
    setSaving(true);
    setSuccess('');
    setError('');
    try {
      const payload: Record<string, unknown> = {
        api_base_url: apiBaseUrl,
        api_model: apiModel,
        is_active: isActive,
        low_credit_threshold: lowThreshold,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();

      const res = await api.put('/dashboard/ai-config/', payload);
      setSuccess(res.data.message || 'Saqlandi!');
      setApiKey('');
      setApiKeyMasked(res.data.api_key_masked || '');
      setApiKeySet(Boolean(res.data.api_key_set));
      setTimeout(() => setSuccess(''), 4000);
      // URL avtomatik tuzatilgan bo'lsa yangilash
      if (res.data.url_corrected && res.data.api_base_url) {
        setApiBaseUrl(res.data.api_base_url);
      }
      if (res.data.api_key_set && isActive) fetchCredits();
    } catch (err: any) {
      setError(err.response?.data?.error || 'Xatolik yuz berdi');
      setTimeout(() => setError(''), 5000);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveCalcTexts = async () => {
    setCalcSaving(true);
    setCalcSuccess('');
    try {
      await api.put('/dashboard/calculator-texts/', {
        lang: calcLang,
        texts: calcTexts[calcLang] || {},
      });
      setCalcSuccess(`${LANG_NAMES[calcLang] || calcLang} uchun matnlar saqlandi!`);
      setTimeout(() => setCalcSuccess(''), 4000);
    } catch (err: any) {
      alert(err.response?.data?.error || 'Xatolik yuz berdi');
    } finally {
      setCalcSaving(false);
    }
  };

  const handleCalcTextChange = (key: string, value: string) => {
    setCalcTexts((prev) => ({
      ...prev,
      [calcLang]: { ...(prev[calcLang] || {}), [key]: value },
    }));
  };

  const handleTestApi = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.post('/dashboard/ai-test/');
      setTestResult(res.data);
    } catch (err: any) {
      setTestResult({
        success: false,
        error: err.response?.data?.error || 'Test amalga oshmadi. Tarmoq xatosi.',
      });
    } finally {
      setTesting(false);
    }
  };

  if (!isSuperAdmin) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 py-24 text-center">
        <ShieldAlert className="text-rose-500" size={52} />
        <h1 className="text-2xl font-extrabold text-slate-900 dark:text-white">Ruxsat etilmagan</h1>
        <p className="text-slate-500 text-sm max-w-md">
          AI API kaliti va kalkulyator matnlarini faqat super administrator boshqarishi mumkin.
        </p>
        <button
          onClick={() => router.push('/admin')}
          className="px-5 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-bold"
        >
          Dashboardga qaytish
        </button>
      </div>
    );
  }

  if (loading) {
    return <div className="animate-pulse h-96 bg-slate-200 dark:bg-white/5 rounded-2xl" />;
  }

  const currentCalcTexts = calcTexts[calcLang] || {};

  return (
    <div className="flex flex-col gap-6 max-w-5xl">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white flex items-center gap-3">
          <Brain className="text-violet-500" size={28} /> AI Sozlamalari
        </h1>
        <p className="text-slate-500 text-sm">
          API kaliti, kredit monitoring va kalkulyator matnlarini boshqarish
        </p>
      </div>

      {success && (
        <div className="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 text-sm font-semibold flex items-center gap-2 border border-emerald-200 dark:border-emerald-500/20">
          <Check size={18} /> {success}
        </div>
      )}
      {error && (
        <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-sm font-semibold flex items-center gap-2 border border-rose-200 dark:border-rose-500/20">
          <AlertTriangle size={18} /> {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* API Config */}
        <div className="lg:col-span-7 flex flex-col gap-6">
          <div className="bg-white dark:bg-white/[0.03] rounded-2xl border border-slate-200 dark:border-white/5 p-6 flex flex-col gap-5">
            <h2 className="text-lg font-bold text-slate-800 dark:text-white flex items-center gap-2 border-b border-slate-100 dark:border-white/5 pb-4">
              <Key className="text-violet-500" size={20} /> API Kaliti va Sozlamalar
            </h2>

            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-bold text-slate-600 dark:text-slate-400">
                API Kaliti{' '}
                {apiKeySet && (
                  <span className="text-emerald-500 text-xs ml-2">✓ Kiritilgan ({apiKeyMasked})</span>
                )}
              </label>
              <div className="relative">
                <input
                  type={showKey ? 'text' : 'password'}
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={apiKeySet ? "Yangi kalit kiriting (eski o'rniga)" : 'API kalitini kiriting (masalan: sk-or-...)'}
                  className="w-full px-4 py-3 pr-12 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#080711] text-sm focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:focus:ring-violet-500/20 outline-none transition-all text-slate-800 dark:text-white font-mono"
                />
                <button
                  type="button"
                  onClick={() => setShowKey(!showKey)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                >
                  {showKey ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              <p className="text-xs text-slate-400">
                <Shield size={12} className="inline mr-1" />
                API kaliti xavfsiz saqlanadi va faqat superadmin tomonidan boshqariladi.
              </p>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-bold text-slate-600 dark:text-slate-400">API Server manzili</label>
              <input
                type="url"
                value={apiBaseUrl}
                onChange={(e) => setApiBaseUrl(e.target.value)}
                className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#080711] text-sm focus:border-violet-500 outline-none transition-all text-slate-800 dark:text-white"
              />
              <p className="text-xs text-slate-400">
                OpenRouter: https://openrouter.ai/api/v1 | OpenAI: https://api.openai.com/v1
              </p>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-bold text-slate-600 dark:text-slate-400">AI Model</label>
              <input
                type="text"
                list="ai-model-options"
                value={apiModel}
                onChange={(e) => setApiModel(e.target.value)}
                placeholder="Masalan: deepseek-chat yoki gpt-4o-mini"
                className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#080711] text-sm focus:border-violet-500 outline-none transition-all text-slate-800 dark:text-white"
              />
              <datalist id="ai-model-options">
                {DEFAULT_MODELS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label} ({m.provider})
                  </option>
                ))}
              </datalist>
              <p className="text-xs text-slate-400">
                Ro&apos;yxatdan tanlang yoki o&apos;z modelingizni yozing (masalan: deepseek-chat, llama-3.3-70b-versatile).
              </p>
            </div>

            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={isActive}
                onChange={(e) => setIsActive(e.target.checked)}
                className="rounded border-slate-300 text-violet-600 focus:ring-violet-500 h-5 w-5"
              />
              <div>
                <div className="text-sm font-bold text-slate-800 dark:text-slate-200">AI faol</div>
                <div className="text-xs text-slate-500">
                  O&apos;chirilgan holda foydalanuvchilar tayyor javoblarni ko&apos;radi
                </div>
              </div>
            </label>

            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-bold text-slate-600 dark:text-slate-400">
                Past kredit chegarasi (ogohlantirish uchun, $)
              </label>
              <input
                type="number"
                step="0.1"
                min="0"
                value={lowThreshold}
                onChange={(e) => setLowThreshold(Number(e.target.value))}
                className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#080711] text-sm outline-none w-40 text-slate-800 dark:text-white"
              />
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                onClick={handleSaveConfig}
                disabled={saving}
                className="px-6 py-3 rounded-xl bg-violet-600 hover:bg-violet-500 text-white font-bold text-sm transition-all shadow-lg shadow-violet-600/30 flex items-center justify-center gap-2 disabled:opacity-70"
              >
                <Save size={18} /> {saving ? 'Saqlanmoqda...' : 'API Sozlamalarini Saqlash'}
              </button>

              <button
                onClick={handleTestApi}
                disabled={testing || !apiKeySet}
                className="px-5 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm transition-all shadow-lg shadow-emerald-600/30 flex items-center justify-center gap-2 disabled:opacity-70"
              >
                <PlayCircle size={18} /> {testing ? 'Test qilinmoqda...' : 'API ni Test qilish'}
              </button>
            </div>

            {testResult && (
              <div className={`p-4 rounded-xl border flex items-start gap-3 ${
                testResult.success
                  ? 'bg-emerald-50 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/20'
                  : 'bg-rose-50 dark:bg-rose-500/10 border-rose-200 dark:border-rose-500/20'
              }`}>
                {testResult.success ? (
                  <CheckCircle2 size={20} className="text-emerald-500 mt-0.5 shrink-0" />
                ) : (
                  <XCircle size={20} className="text-rose-500 mt-0.5 shrink-0" />
                )}
                <div className="flex flex-col gap-1">
                  <p className={`text-sm font-bold ${testResult.success ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400'}`}>
                    {testResult.success ? testResult.message : 'API test muvaffaqiyatsiz'}
                  </p>
                  {testResult.reply && (
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      <span className="font-semibold">AI javobi:</span> {testResult.reply}
                    </p>
                  )}
                  {testResult.model && (
                    <p className="text-xs text-slate-400">Model: {testResult.model}</p>
                  )}
                  {testResult.error && (
                    <p className="text-xs text-rose-600 dark:text-rose-300">{testResult.error}</p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Credit Monitor */}
        <div className="lg:col-span-5 flex flex-col gap-6">
          <div
            className={`bg-white dark:bg-white/[0.03] rounded-2xl border p-6 flex flex-col gap-4 ${
              credits?.is_low ? 'border-amber-300 dark:border-amber-500/30' : 'border-slate-200 dark:border-white/5'
            }`}
          >
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-white/5 pb-3">
              <h2 className="text-lg font-bold text-slate-800 dark:text-white flex items-center gap-2">
                <Gauge className="text-blue-500" size={20} /> Kredit Monitor
              </h2>
              <button
                onClick={fetchCredits}
                disabled={creditsLoading || !apiKeySet}
                className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-white/5 text-slate-400 hover:text-slate-600 transition-all disabled:opacity-40"
                title="Kreditni yangilash"
              >
                <RefreshCw size={16} className={creditsLoading ? 'animate-spin' : ''} />
              </button>
            </div>

            {!apiKeySet ? (
              <div className="text-center py-8 text-slate-400 text-sm">
                <Key size={32} className="mx-auto mb-3 opacity-30" />
                <p>Avval API kalitini kiriting</p>
              </div>
            ) : credits ? (
              <div className="flex flex-col gap-4">
                {credits.is_free_tier ? (
                  <div className="p-4 rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20">
                    <div className="flex items-center gap-2 text-blue-600 font-bold text-sm">
                      <Zap size={16} /> Bepul tarif (Free Tier)
                    </div>
                    <p className="text-xs text-blue-500 mt-1">
                      Cheksiz so&apos;rovlar (rate limit bilan cheklangan). Ishlatilgan: ${credits.used_credits?.toFixed(4)}
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="flex justify-between text-sm">
                      <span className="text-slate-500">Qolgan kredit:</span>
                      <span className={`font-bold ${credits.is_low ? 'text-amber-500' : 'text-emerald-500'}`}>
                        ${credits.remaining_credits?.toFixed(4)}
                      </span>
                    </div>
                    <div className="w-full bg-slate-100 dark:bg-white/5 rounded-full h-3 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          credits.is_low ? 'bg-amber-500' : 'bg-emerald-500'
                        }`}
                        style={{
                          width:
                            credits.total_credits > 0
                              ? `${Math.max(2, (credits.remaining_credits / credits.total_credits) * 100)}%`
                              : '100%',
                        }}
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5">
                        <div className="text-slate-400">Jami</div>
                        <div className="font-bold text-slate-700 dark:text-slate-200">
                          ${credits.total_credits?.toFixed(4)}
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5">
                        <div className="text-slate-400">Ishlatilgan</div>
                        <div className="font-bold text-slate-700 dark:text-slate-200">
                          ${credits.used_credits?.toFixed(4)}
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {credits.is_low && !credits.is_free_tier && (
                  <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 flex items-start gap-2">
                    <AlertTriangle size={16} className="text-amber-500 mt-0.5 shrink-0" />
                    <div>
                      <p className="text-amber-700 dark:text-amber-400 text-xs font-bold">Ogohlantirish!</p>
                      <p className="text-amber-600 dark:text-amber-300 text-xs">
                        Kredit miqdori past chegaraga (${lowThreshold}) yetdi. AI xizmati to&apos;xtab qolishi mumkin.
                      </p>
                    </div>
                  </div>
                )}

                {credits.error && <p className="text-xs text-rose-500">{credits.error}</p>}

                <div className="flex items-center gap-2 text-[10px] text-slate-400">
                  <Activity size={10} />
                  Har 30 soniyada avtomatik yangilanadi
                  {credits.last_checked && (
                    <span>• Oxirgi: {new Date(credits.last_checked).toLocaleTimeString('uz-UZ')}</span>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-center py-6">
                <RefreshCw size={24} className="mx-auto mb-2 text-slate-300 animate-spin" />
                <p className="text-xs text-slate-400">Tekshirilmoqda...</p>
              </div>
            )}
          </div>

          <div className="bg-white dark:bg-white/[0.03] rounded-2xl border border-slate-200 dark:border-white/5 p-5">
            <h3 className="text-sm font-bold text-slate-700 dark:text-slate-300 mb-3 flex items-center gap-2">
              <Database size={16} className="text-slate-400" /> Tezkor ma&apos;lumot
            </h3>
            <div className="flex flex-col gap-2 text-xs text-slate-500">
              <p>• <strong>OpenRouter</strong> — 50+ AI model, bepul tarif mavjud</p>
              <p>• Bepul modellar: DeepSeek, Gemini Flash, Llama, Mistral</p>
              <p>
                • API kalitini{' '}
                <a href="https://openrouter.ai/settings/keys" target="_blank" rel="noopener noreferrer" className="text-violet-500 underline">
                  openrouter.ai/settings/keys
                </a>{' '}
                dan oling
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Calculator Texts */}
      <div className="bg-white dark:bg-white/[0.03] rounded-2xl border border-slate-200 dark:border-white/5 p-6 flex flex-col gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-white/5 pb-4">
          <h2 className="text-lg font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <Languages className="text-indigo-500" size={20} /> Kalkulyator Matnlari (Ko&apos;p tilli)
          </h2>
          <div className="flex items-center gap-2">
            {availableLangs.map((lang) => (
              <button
                key={lang}
                onClick={() => setCalcLang(lang)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                  calcLang === lang
                    ? 'bg-indigo-600 text-white shadow'
                    : 'bg-slate-100 dark:bg-white/5 text-slate-500 hover:bg-slate-200'
                }`}
              >
                {LANG_NAMES[lang] || lang.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {calcSuccess && (
          <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 text-sm font-semibold flex items-center gap-2">
            <Check size={16} /> {calcSuccess}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {[
            { key: 'page_badge', label: "Sahifa Nishoni (Badge)" },
            { key: 'page_title', label: "Sahifa Sarlavhasi" },
            { key: 'page_subtitle', label: "Sahifa Tavsifi" },
            { key: 'construction_title', label: "Qurilish Sarlavhasi" },
            { key: 'construction_desc', label: "Qurilish Tavsifi" },
            { key: 'renovation_title', label: "Ta'mirlash Sarlavhasi" },
            { key: 'renovation_desc', label: "Ta'mirlash Tavsifi" },
            { key: 'preset_label', label: "Shablon Yorlig'i" },
            { key: 'total_label', label: "Umumiy Smeta" },
            { key: 'construction_params_title', label: "Qurilish Parametrlari Sarlavhasi" },
            { key: 'renovation_params_title', label: "Ta'mirlash Parametrlari Sarlavhasi" },
            { key: 'area_label', label: "Maydon Yorlig'i" },
            { key: 'floors_label', label: "Qavatlar" },
            { key: 'wall_material_label', label: "Devor Materiali" },
            { key: 'finish_label', label: "Pardoz Darajasi" },
            { key: 'roof_label', label: "Tom Qoplamasi" },
            { key: 'heating_label', label: "Isitish Tizimi" },
            { key: 'basement_label', label: "Yerto'la Yorlig'i" },
            { key: 'materials_title', label: "Materiallar Sarlavhasi" },
            { key: 'breakdown_title', label: "Xarajatlar Bo'linishi" },
            { key: 'per_m2_label', label: "1 m² narxi" },
            { key: 'materials_cost_label', label: "Materiallar Xarajati" },
            { key: 'labor_cost_label', label: "Ish Haqi" },
            { key: 'duration_label', label: "Taxminiy Muddat" },
            { key: 'days_suffix', label: "Kun so'zi" },
          ].map((field) => (
            <div key={field.key} className="flex flex-col gap-1">
              <label className="text-xs font-semibold text-slate-500">{field.label}</label>
              <input
                type="text"
                value={currentCalcTexts[field.key] || ''}
                onChange={(e) => handleCalcTextChange(field.key, e.target.value)}
                placeholder={field.label}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#080711] text-sm focus:border-indigo-500 outline-none transition-all text-slate-800 dark:text-white"
              />
            </div>
          ))}
        </div>

        <button
          onClick={handleSaveCalcTexts}
          disabled={calcSaving}
          className="px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-sm transition-all shadow-lg shadow-indigo-600/30 flex items-center justify-center gap-2 disabled:opacity-70 w-fit"
        >
          <Save size={18} /> {calcSaving ? 'Saqlanmoqda...' : `${LANG_NAMES[calcLang] || calcLang} uchun Saqlash`}
        </button>
      </div>
    </div>
  );
}

