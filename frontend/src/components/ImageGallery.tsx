'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  X, ChevronLeft, ChevronRight, ZoomIn, ZoomOut,
  RotateCw, Maximize2, Download, Trash2,
} from 'lucide-react';

export interface GalleryImage {
  src: string;
  alt?: string;
}

interface ImageGalleryProps {
  images: GalleryImage[];
  index: number;
  open: boolean;
  onClose: () => void;
  onIndexChange: (i: number) => void;
  onDelete?: (i: number) => void;
  title?: string;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 5;
const STEP = 0.5;

/**
 * To'liq ekranli rasm galereyasi (lightbox).
 * Ko'rish, kattalashtirish (zoom), aylantirish, siljitish (pan),
 * oldingi/keyingi rasmga o'tish, yuklab olish va o'chirishni qo'llab-quvvatlaydi.
 * Klaviatura: Esc — yopish, ←/→ — navigatsiya, +/- — zoom, 0 — tiklash.
 */
export default function ImageGallery({
  images, index, open, onClose, onIndexChange, onDelete, title,
}: ImageGalleryProps) {
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragRef = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);

  const total = images.length;
  const current = images[index]?.src ?? '';

  const reset = useCallback(() => {
    setZoom(1);
    setRotation(0);
    setOffset({ x: 0, y: 0 });
  }, []);

  const goTo = useCallback((i: number) => {
    if (total === 0) return;
    onIndexChange((i + total) % total);
    reset();
  }, [total, onIndexChange, reset]);

  const zoomBy = useCallback((delta: number) => {
    setZoom(z => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, +(z + delta).toFixed(2))));
  }, []);

  /* Har ochilganda yoki rasm almashganda holatni tiklaymiz */
  useEffect(() => { if (open) reset(); }, [open, index, reset]);

  /* Orqa fon skrollini bloklash */
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prev; };
  }, [open]);

  /* Klaviatura boshqaruvi */
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      else if (e.key === 'ArrowLeft') goTo(index - 1);
      else if (e.key === 'ArrowRight') goTo(index + 1);
      else if (e.key === '+' || e.key === '=') zoomBy(STEP);
      else if (e.key === '-' || e.key === '_') zoomBy(-STEP);
      else if (e.key === '0') reset();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, index, goTo, onClose, zoomBy, reset]);

  /* Sichqoncha g'ildiragi bilan zoom */
  const onWheel = (e: React.WheelEvent) => {
    zoomBy(e.deltaY < 0 ? 0.3 : -0.3);
  };

  /* Zoom qilinganda sichqoncha bilan siljitish (pan) */
  const onMouseDown = (e: React.MouseEvent) => {
    if (zoom <= 1) return;
    e.preventDefault();
    dragRef.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
    setDragging(true);
  };
  const onMouseMove = (e: React.MouseEvent) => {
    const d = dragRef.current;
    if (!d) return;
    setOffset({ x: d.ox + (e.clientX - d.x), y: d.oy + (e.clientY - d.y) });
  };
  const endDrag = () => { dragRef.current = null; setDragging(false); };

  if (!open || total === 0) return null;

  return (
    <div
      className="fixed inset-0 z-[200] flex flex-col bg-black/95 backdrop-blur-sm animate-fadeIn"
      onClick={onClose}
    >
      {/* Yuqori panel */}
      <div
        className="flex items-center justify-between gap-3 px-4 py-3 text-white shrink-0"
        onClick={e => e.stopPropagation()}
      >
        <span className="text-sm font-semibold truncate max-w-[50%]">{title || 'Rasm galereyasi'}</span>
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-white/70 mr-1 tabular-nums">{index + 1} / {total}</span>
          {onDelete && (
            <button
              type="button"
              onClick={() => onDelete(index)}
              title="Rasmni o'chirish"
              className="w-9 h-9 rounded-xl bg-white/10 hover:bg-rose-600 flex items-center justify-center transition-all"
            >
              <Trash2 size={16} />
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            title="Yopish (Esc)"
            className="w-9 h-9 rounded-xl bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
          >
            <X size={18} />
          </button>
        </div>
      </div>

      {/* Asosiy ko'rinish */}
      <div
        className="relative flex-1 flex items-center justify-center overflow-hidden select-none"
        onClick={e => e.stopPropagation()}
        onWheel={onWheel}
        onMouseDown={onMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={endDrag}
        onMouseLeave={endDrag}
        style={{ cursor: zoom > 1 ? (dragging ? 'grabbing' : 'grab') : 'default' }}
      >
        {total > 1 && (
          <button
            type="button"
            onClick={() => goTo(index - 1)}
            title="Oldingi (←)"
            className="absolute left-2 sm:left-4 z-10 w-11 h-11 rounded-full bg-white/10 hover:bg-white/25 text-white flex items-center justify-center transition-all"
          >
            <ChevronLeft size={22} />
          </button>
        )}

        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={current}
          alt={images[index]?.alt || ''}
          draggable={false}
          className="max-h-full max-w-full object-contain will-change-transform"
          style={{
            transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom}) rotate(${rotation}deg)`,
            transition: dragging ? 'none' : 'transform 0.15s ease-out',
          }}
        />

        {total > 1 && (
          <button
            type="button"
            onClick={() => goTo(index + 1)}
            title="Keyingi (→)"
            className="absolute right-2 sm:right-4 z-10 w-11 h-11 rounded-full bg-white/10 hover:bg-white/25 text-white flex items-center justify-center transition-all"
          >
            <ChevronRight size={22} />
          </button>
        )}
      </div>

      {/* Boshqaruv paneli + kichik rasmlar */}
      <div
        className="flex flex-col items-center gap-3 px-4 pt-2 pb-4 shrink-0"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 flex-wrap justify-center">
          <button type="button" onClick={() => zoomBy(-STEP)} title="Kichiklashtirish (-)"
            className="w-10 h-10 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all">
            <ZoomOut size={18} />
          </button>
          <span className="text-white/80 text-xs font-semibold w-12 text-center tabular-nums">
            {Math.round(zoom * 100)}%
          </span>
          <button type="button" onClick={() => zoomBy(STEP)} title="Kattalashtirish (+)"
            className="w-10 h-10 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all">
            <ZoomIn size={18} />
          </button>
          <button type="button" onClick={() => setRotation(r => r + 90)} title="Aylantirish"
            className="w-10 h-10 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all">
            <RotateCw size={18} />
          </button>
          <button type="button" onClick={reset} title="Asl holatga (0)"
            className="w-10 h-10 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all">
            <Maximize2 size={18} />
          </button>
          <a href={current} download target="_blank" rel="noopener noreferrer" title="Yuklab olish"
            className="w-10 h-10 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all">
            <Download size={18} />
          </a>
        </div>

        {total > 1 && (
          <div className="flex gap-2 overflow-x-auto max-w-full pb-1 hide-scrollbar">
            {images.map((img, i) => (
              <button
                key={i}
                type="button"
                onClick={() => goTo(i)}
                className={`w-14 h-14 rounded-lg overflow-hidden shrink-0 border-2 transition-all ${
                  i === index ? 'border-blue-500 opacity-100' : 'border-white/20 opacity-60 hover:opacity-100'
                }`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={img.src} alt="" className="w-full h-full object-cover" />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
