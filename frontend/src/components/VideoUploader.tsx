'use client';

import { useEffect, useRef, useState } from 'react';
import { Link2, Upload, X, AlertCircle, MonitorPlay, Film, Info } from 'lucide-react';
import { getYouTubeEmbedUrl } from '@/lib/video';

export const MAX_VIDEO_MB = 50;

interface VideoUploaderProps {
  videoUrl: string;
  onChangeVideoUrl: (v: string) => void;
  videoFile: File | null;
  onChangeVideoFile: (f: File | null) => void;
  /** Boshlang'ich tanlangan usul (tahrirlashda kerak bo'ladi). */
  initialMode?: Mode;
  /** Serverda allaqachon saqlangan video fayl havolasi. */
  existingVideoUrl?: string | null;
  /** Saqlangan video faylni o'chirish so'ralganda chaqiriladi. */
  onRemoveExisting?: () => void;
}

type Mode = 'youtube' | 'file';

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * E'lon uchun video qo'shishning ikki usuli:
 *  1. YouTube havolasi kiritish
 *  2. Mahalliy kompyuterdan MP4 fayl yuklash
 */
export default function VideoUploader({
  videoUrl, onChangeVideoUrl, videoFile, onChangeVideoFile,
  initialMode, existingVideoUrl, onRemoveExisting,
}: VideoUploaderProps) {
  const [mode, setMode] = useState<Mode>(initialMode ?? (videoFile ? 'file' : 'youtube'));
  const [error, setError] = useState('');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  /* Tanlangan fayl uchun vaqtinchalik ko'rish havolasini boshqarish */
  useEffect(() => {
    if (!videoFile) { setPreviewUrl(null); return; }
    const url = URL.createObjectURL(videoFile);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [videoFile]);

  const switchMode = (next: Mode) => {
    if (next === mode) return;
    setError('');
    if (next === 'youtube') onChangeVideoFile(null);
    else onChangeVideoUrl('');
    setMode(next);
  };

  const handleFile = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const f = files[0];
    const isMp4 = f.type === 'video/mp4' || f.name.toLowerCase().endsWith('.mp4');
    if (!isMp4) { setError('Faqat MP4 formatdagi video yuklash mumkin.'); return; }
    if (f.size > MAX_VIDEO_MB * 1024 * 1024) {
      setError(`Video hajmi ${MAX_VIDEO_MB}MB dan oshmasligi kerak.`); return;
    }
    setError('');
    onChangeVideoFile(f);
  };

  const embedUrl = getYouTubeEmbedUrl(videoUrl);

  return (
    <div className="flex flex-col gap-3">
      <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
        <Film size={14} /> Video (ixtiyoriy)
      </label>

      {/* Usul tanlash */}
      <div className="grid grid-cols-2 gap-2 p-1 rounded-2xl bg-[var(--bg-2)] border border-[var(--border)]">
        <button type="button" onClick={() => switchMode('youtube')}
          className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-semibold transition-all ${
            mode === 'youtube' ? 'bg-blue-600 text-white shadow' : 'text-[var(--text-3)] hover:text-[var(--text-2)]'
          }`}>
          <MonitorPlay size={16} /> YouTube havolasi
        </button>
        <button type="button" onClick={() => switchMode('file')}
          className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-semibold transition-all ${
            mode === 'file' ? 'bg-blue-600 text-white shadow' : 'text-[var(--text-3)] hover:text-[var(--text-2)]'
          }`}>
          <Upload size={16} /> MP4 yuklash
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-xs text-rose-600 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 rounded-xl px-3 py-2">
          <AlertCircle size={14} className="shrink-0" /> {error}
        </div>
      )}

      {/* YouTube rejimi */}
      {mode === 'youtube' && (
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <Link2 size={16} className="text-[var(--text-3)] shrink-0" />
            <input type="url" placeholder="https://youtube.com/watch?v=..."
              value={videoUrl}
              onChange={e => { onChangeVideoUrl(e.target.value); setError(''); }}
              className="glass-input flex-1 px-4 py-3" />
          </div>
          {videoUrl && !embedUrl && (
            <p className="text-xs text-amber-600 flex items-center gap-1">
              <AlertCircle size={12} /> Havola YouTube videosiga o&apos;xshamaydi
            </p>
          )}
          {embedUrl && (
            <div className="rounded-2xl overflow-hidden border border-[var(--border)] aspect-video bg-black">
              <iframe
                src={embedUrl}
                title="YouTube video"
                className="w-full h-full"
                style={{ border: 0 }}
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                allowFullScreen
              />
            </div>
          )}
          <p className="text-xs text-[var(--text-3)]">YouTube videosi havolasini kiriting</p>
        </div>
      )}

      {/* Fayl rejimi */}
      {mode === 'file' && (
        <div className="flex flex-col gap-3">
          {videoFile ? (
            <div className="flex flex-col gap-3">
              {previewUrl && (
                <div className="rounded-2xl overflow-hidden border border-[var(--border)] bg-black">
                  <video src={previewUrl} controls playsInline preload="metadata" className="w-full max-h-72" />
                </div>
              )}
              <div className="flex items-center gap-3 p-3 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
                <Film size={20} className="text-blue-500 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-[var(--text)] truncate">{videoFile.name}</p>
                  <p className="text-xs text-[var(--text-3)]">{formatSize(videoFile.size)}</p>
                </div>
                <button type="button" onClick={() => { onChangeVideoFile(null); if (inputRef.current) inputRef.current.value = ''; }}
                  title="Videoni olib tashlash"
                  className="w-8 h-8 rounded-full bg-black/10 dark:bg-white/10 text-[var(--text-2)] hover:bg-rose-600 hover:text-white flex items-center justify-center transition-all">
                  <X size={14} />
                </button>
              </div>
            </div>
          ) : existingVideoUrl ? (
            <div className="flex flex-col gap-3">
              <div className="rounded-2xl overflow-hidden border border-[var(--border)] bg-black">
                <video src={existingVideoUrl} controls playsInline preload="metadata" className="w-full max-h-72" />
              </div>
              <div className="flex items-center gap-3 p-3 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
                <Film size={20} className="text-emerald-500 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-[var(--text)]">Joriy yuklangan video</p>
                  <p className="text-xs text-[var(--text-3)]">Almashtirish yoki o&apos;chirish mumkin</p>
                </div>
                <button type="button" onClick={() => inputRef.current?.click()}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-bold hover:bg-blue-500 transition-all">
                  Almashtirish
                </button>
                <button type="button" onClick={() => onRemoveExisting?.()}
                  title="Videoni o'chirish"
                  className="w-8 h-8 rounded-full bg-black/10 dark:bg-white/10 text-[var(--text-2)] hover:bg-rose-600 hover:text-white flex items-center justify-center transition-all">
                  <X size={14} />
                </button>
              </div>
            </div>
          ) : (
            <div
              className="border-2 border-dashed border-[var(--border)] rounded-2xl p-6 text-center cursor-pointer hover:border-blue-400 hover:bg-blue-50/50 dark:hover:bg-blue-500/5 transition-all"
              onClick={() => inputRef.current?.click()}
              onDragOver={e => e.preventDefault()}
              onDrop={e => { e.preventDefault(); handleFile(e.dataTransfer.files); }}>
              <Upload size={30} className="text-[var(--text-3)] mx-auto mb-2" />
              <p className="font-semibold text-[var(--text-2)] text-sm">MP4 videoni bu yerga tashlang yoki bosing</p>
              <p className="text-xs text-[var(--text-3)] mt-1">MP4 • Maksimal {MAX_VIDEO_MB}MB</p>
            </div>
          )}
          <input ref={inputRef} type="file" accept="video/mp4,.mp4" className="hidden"
            onChange={e => handleFile(e.target.files)} />
        </div>
      )}

      <p className="text-xs text-[var(--text-3)] flex items-start gap-1">
        <Info size={12} className="shrink-0 mt-0.5" />
        YouTube havolasi yoki MP4 fayl — bir usulni tanlang.
      </p>
    </div>
  );
}
