import { useMemo, useState } from 'react';
import { X, Box, Rotate3d, Sparkles } from 'lucide-react';
import type { LookItem } from '../types/showroom';

interface CollectionOverlayProps {
  open: boolean;
  brand: string;
  season: string;
  looks: LookItem[];
  currentIndex: number;
  onSelect: (index: number) => void;
  onClose: () => void;
}

export function CollectionOverlay({
  open,
  brand,
  season,
  looks,
  currentIndex,
  onSelect,
  onClose,
}: CollectionOverlayProps) {
  const [selectedCollection, setSelectedCollection] = useState<string>('ALL');

  const collections = useMemo(() => {
    const map = new Map<string, number>();
    for (const look of looks) {
      map.set(look.collectionZh, (map.get(look.collectionZh) ?? 0) + 1);
    }
    return Array.from(map.entries());
  }, [looks]);

  const filtered = useMemo(() => {
    return looks
      .map((item, idx) => ({ item, idx }))
      .filter(({ item }) => selectedCollection === 'ALL' || item.collectionZh === selectedCollection);
  }, [looks, selectedCollection]);

  if (!open) return null;

  return (
    <div className="collection-overlay is-open" role="dialog" aria-modal="true" aria-label="全系列画廊">
      <div className="collection-sticky">
        <div className="collection-sticky-inner">
          <div className="collection-head">
            <div>
              <span className="collection-kicker">{season}</span>
              <h2 className="collection-heading">{brand} · 全系列画廊</h2>
            </div>
            <button type="button" className="close-btn" onClick={onClose} aria-label="Close collection">
              <X size={18} />
            </button>
          </div>

          <div className="collection-filters" role="tablist" aria-label="系列筛选">
            <button
              type="button"
              role="tab"
              aria-selected={selectedCollection === 'ALL'}
              className={`filter-chip ${selectedCollection === 'ALL' ? 'is-active' : ''}`}
              onClick={() => setSelectedCollection('ALL')}
            >
              全部 <span>{looks.length}</span>
            </button>
            {collections.map(([name, count]) => (
              <button
                key={name}
                type="button"
                role="tab"
                aria-selected={selectedCollection === name}
                className={`filter-chip ${selectedCollection === name ? 'is-active' : ''}`}
                onClick={() => setSelectedCollection(name)}
              >
                {name} <span>{count}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="collection-inner">
        <div className="lookbook-grid">
          {filtered.map(({ item, idx }) => {
            const isCurrent = idx === currentIndex;
            return (
              <button
                key={item.id}
                type="button"
                className={`lookbook-card ${isCurrent ? 'is-current' : ''}`}
                onClick={() => {
                  onSelect(idx);
                  onClose();
                }}
              >
                <div className="card-media">
                  {item.posterUrl ? (
                    <img src={item.posterUrl} alt={item.title} loading="lazy" />
                  ) : (
                    <div className="card-placeholder">
                      <Box size={28} />
                      <span>{item.formatHint?.toUpperCase() || '3DGS'}</span>
                    </div>
                  )}
                  <span className={`card-badge ${item.mode === 'full-3d' ? 'is-full3d' : ''}`}>
                    {item.mode === 'full-3d' ? <Rotate3d size={11} /> : <Box size={11} />}
                    <span>{item.mode === 'full-3d' ? '全视角 3D' : '环拍'}</span>
                  </span>
                  {item.isLocal && (
                    <span className="card-local-badge">
                      <Sparkles size={10} /> 新加入
                    </span>
                  )}
                </div>
                <div className="card-top">
                  <span className="thumb-num">{item.number}</span>
                  <span className="card-col">{item.collectionZh}</span>
                </div>
                <div className="card-title">{item.title}</div>
                <div className="card-en">{item.titleEn}</div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
