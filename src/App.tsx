import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Copy,
  Grid2x2,
  Moon,
  Pause,
  Play,
  Plus,
  Rotate3d,
  RotateCcw,
  SlidersHorizontal,
  Sun,
  Box,
} from 'lucide-react';
import { CollectionOverlay } from './components/CollectionOverlay';
import { ControlsPopover } from './components/ControlsPopover';
import { StudioDrawer } from './components/StudioDrawer';
import { SplatViewerEngine } from './engine/SplatViewerEngine';
import type { CatalogData, ControlSettings, LookItem, ThemeMode } from './types/showroom';
import {
  isLocalOrDebugEnvironment,
  loadControls,
  loadTheme,
  saveControls,
  saveTheme,
} from './utils/storage';
import { resolveLookIndex, syncLookUrl } from './utils/url';

export default function App() {
  const [catalog, setCatalog] = useState<CatalogData | null>(null);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [theme, setTheme] = useState<ThemeMode>(() => loadTheme());
  const [controls, setControls] = useState<ControlSettings>(() => loadControls());
  const [autoRotate, setAutoRotate] = useState(true);
  const [activePresetId, setActivePresetId] = useState<string>('full');

  const [galleryOpen, setGalleryOpen] = useState(false);
  const [controlsOpen, setControlsOpen] = useState(false);
  const [studioOpen, setStudioOpen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [loadPhase, setLoadPhase] = useState<'downloading' | 'decoding'>('downloading');
  const [loadRatio, setLoadRatio] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [splatStats, setSplatStats] = useState<{ splatCount: number; boundsRadius: number } | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [toast, setToast] = useState<{ tag: string; message: string } | null>(null);

  const [engineReady, setEngineReady] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const engineRef = useRef<SplatViewerEngine | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const retryNonceRef = useRef(0);
  const [reloadNonce, setReloadNonce] = useState(0);

  const isLocalHost = useMemo(() => isLocalOrDebugEnvironment(), []);
  const looks = catalog?.looks ?? [];
  const currentLook = looks[currentIndex] ?? null;

  const showToast = useCallback((tag: string, message: string) => {
    setToast({ tag, message });
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(null), 2600);
  }, []);

  // Load initial catalog.json
  useEffect(() => {
    let cancelled = false;
    const loadJson = (url: string) =>
      fetch(url).then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<CatalogData>;
      });
    // 优先加载本地私有镜像 catalog.local.json（git 忽略，不入库）；?catalog=demo 强制使用内置演示
    const forceDemo = new URLSearchParams(window.location.search).get('catalog') === 'demo';
    (forceDemo ? Promise.reject(new Error('demo')) : loadJson('./catalog.local.json'))
      .then((d) => {
        if (!d || !Array.isArray(d.looks) || d.looks.length === 0) throw new Error('empty');
        return d;
      })
      .catch(() => loadJson('./catalog.json'))
      .then((data) => {
        if (cancelled) return;
        setCatalog(data);
        const param = new URLSearchParams(window.location.search).get('look');
        const idx = resolveLookIndex(data.looks, param);
        setCurrentIndex(idx);
        if (data.looks[idx]) {
          syncLookUrl(data.looks[idx].id);
          setActivePresetId(data.looks[idx].presets[0]?.id ?? 'full');
        }
      })
      .catch((err) => {
        if (!cancelled) setCatalogError(err instanceof Error ? err.message : 'catalog.json 加载失败');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Theme & meta color sync
  useEffect(() => {
    saveTheme(theme);
    document.documentElement.dataset.theme = theme;
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute('content', theme === 'paper' ? '#f1eee8' : '#0b0b0d');
    }
    engineRef.current?.setTheme(theme);
  }, [theme]);

  // Persist controls
  useEffect(() => {
    saveControls(controls);
    engineRef.current?.setControls(controls);
  }, [controls]);

  // Sync auto-rotate to engine
  useEffect(() => {
    engineRef.current?.setAutoRotate(autoRotate);
  }, [autoRotate]);

  // Initialize PlayCanvas GSplat engine once catalog renders the <canvas>
  const hasCatalog = catalog !== null;
  useEffect(() => {
    if (!hasCatalog) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const engine = new SplatViewerEngine(canvas, {
      onProgress: (ratio, phase) => {
        setLoadRatio(ratio);
        setLoadPhase(phase);
      },
      onReady: (stats) => {
        setSplatStats(stats);
        setLoading(false);
        setLoadError(null);
      },
      onError: (msg) => {
        setLoading(false);
        setLoadError(msg);
      },
    });
    engine.setTheme(theme);
    engine.setControls(controls);
    engine.setAutoRotate(autoRotate);
    engineRef.current = engine;
    setEngineReady(true);

    return () => {
      setEngineReady(false);
      engine.dispose();
      engineRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasCatalog]);

  // Load current look whenever currentLook, engineReady, or reloadNonce changes
  useEffect(() => {
    if (!currentLook || !engineReady || !engineRef.current) return;
    setLoading(true);
    setLoadPhase('downloading');
    setLoadRatio(0.05);
    setLoadError(null);
    setSplatStats(null);
    setActivePresetId(currentLook.presets[0]?.id ?? 'full');
    syncLookUrl(currentLook.id);

    void engineRef.current.loadModel({
      url: currentLook.modelUrl,
      formatHint: currentLook.formatHint,
      orientation: currentLook.orientation,
      mode: currentLook.mode,
      pitchLimits: currentLook.pitchLimits,
      yawLimits: currentLook.yawLimits,
      defaultView: currentLook.defaultView,
      fitSize: currentLook.fitSize,
    });
  }, [currentLook, engineReady, reloadNonce]);

  const selectLook = useCallback(
    (idx: number) => {
      if (looks.length === 0) return;
      const wrapped = ((idx % looks.length) + looks.length) % looks.length;
      setCurrentIndex(wrapped);
    },
    [looks.length]
  );

  const handlePresetClick = useCallback(
    (presetId: string) => {
      if (!currentLook || !engineRef.current) return;
      const preset = currentLook.presets.find((p) => p.id === presetId);
      if (!preset) return;
      setActivePresetId(preset.id);
      engineRef.current.setTargetPose(
        {
          yaw: preset.yaw,
          pitch: preset.pitch,
          distance: preset.distance,
          target: preset.target,
          fov: preset.fov ?? currentLook.defaultView.fov,
        },
        false
      );
    },
    [currentLook]
  );

  const handleCopyPose = useCallback(async () => {
    if (!engineRef.current) return;
    const pose = engineRef.current.getPose();
    const text = JSON.stringify(pose, null, 2);
    try {
      await navigator.clipboard.writeText(text);
      showToast('POSE COPIED', `已复制机位 JSON (yaw ${pose.yaw}°, dist ${pose.distance})`);
    } catch {
      window.prompt('复制当前机位 JSON：', text);
    }
  }, [showToast]);

  const handleAddLook = useCallback(
    (newLook: LookItem) => {
      setCatalog((prev) => {
        if (!prev) return prev;
        const nextLooks = [...prev.looks, newLook];
        setCurrentIndex(nextLooks.length - 1);
        return { ...prev, looks: nextLooks };
      });
      showToast('LOOK ADDED', `已载入新造型「${newLook.title}」`);
    },
    [showToast]
  );

  const handleExportCatalog = useCallback(() => {
    if (!catalog) return;
    const cleanLooks = catalog.looks.map(({ isLocal: _local, ...rest }) => rest);
    const json = JSON.stringify({ ...catalog, looks: cleanLooks }, null, 2);
    const blob = new Blob([json], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'catalog.json';
    a.click();
    URL.revokeObjectURL(url);
    showToast('EXPORTED', '已导出 catalog.json（本地导入的造型需替换 modelUrl 为静态路径）');
  }, [catalog, showToast]);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')) {
        return;
      }
      if (e.key === 'Escape') {
        setGalleryOpen(false);
        setControlsOpen(false);
        setStudioOpen(false);
      } else if (e.key === 'ArrowLeft') {
        if (!galleryOpen && !studioOpen) selectLook(currentIndex - 1);
      } else if (e.key === 'ArrowRight') {
        if (!galleryOpen && !studioOpen) selectLook(currentIndex + 1);
      } else if (e.key === 'r' || e.key === 'R') {
        engineRef.current?.resetView();
      } else if (e.key === ' ') {
        e.preventDefault();
        setAutoRotate((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [currentIndex, galleryOpen, studioOpen, selectLook]);

  // Drag & drop any .spz/.sog/.ply/.splat straight onto the stage!
  const handleStageDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const files = Array.from(e.dataTransfer.files);
    const splat = files.find((f) => /\.(spz|sog|ply|splat)$/i.test(f.name));
    if (!splat) {
      showToast('UNSUPPORTED', '请拖入 .spz / .sog / .ply / .splat 模型文件');
      return;
    }
    const poster = files.find((f) => /\.(png|jpe?g|webp)$/i.test(f.name));
    const ext = splat.name.split('.').pop()?.toLowerCase() as 'spz' | 'sog' | 'ply' | 'splat';
    const baseName = splat.name.replace(/\.(spz|sog|ply|splat)$/i, '');
    const num = String((catalog?.looks.length ?? 0) + 1).padStart(2, '0');
    handleAddLook({
      id: `drop-${Date.now().toString(36)}`,
      number: num,
      title: baseName,
      titleEn: baseName,
      subtitle: `拖拽预览 · ${ext.toUpperCase()}`,
      collection: 'Custom',
      collectionZh: '自定义',
      mode: 'full-3d',
      modelUrl: URL.createObjectURL(splat),
      posterUrl: poster ? URL.createObjectURL(poster) : undefined,
      orientation: 'y-down',
      pitchLimits: [-36, 76],
      defaultView: { yaw: 0, pitch: 5, distance: 3.9, target: [0, 0, 0], fov: 28 },
      presets: [
        { id: 'full', label: 'Full Look', labelZh: '全景', yaw: 0, pitch: 5, distance: 3.9, target: [0, 0, 0] },
        { id: 'portrait', label: 'Portrait', labelZh: '近颜', yaw: 0, pitch: 6, distance: 1.7, target: [0, 0.45, 0] },
        { id: 'back', label: 'Back', labelZh: '背面', yaw: 180, pitch: 6, distance: 3.9, target: [0, 0, 0] },
      ],
      isLocal: true,
      formatHint: ext,
    });
  };

  const dragHintText =
    controls.dragMode === 'pan'
      ? '左键平移 · 双指旋转 · 捏合缩放 · 双击复位'
      : '左键旋转 · 双指平移 · 捏合缩放 · 双击复位';

  const showCopyPoseBtn = isLocalHost || controls.showDebugPose;

  // Initial boot screen before catalog loads
  if (!catalog) {
    return (
      <div className={`atelier-app theme-${theme}`}>
        <div className="boot-screen">
          <div className="loader-kicker">3D GAUSSIAN SPLATTING</div>
          <div className="loader-title">LUMINA 3DGS</div>
          {catalogError ? (
            <div className="stage-error">
              <p>展厅目录加载失败：{catalogError}</p>
            </div>
          ) : (
            <div className="loader-track boot-track">
              <div className="loader-fill is-indeterminate" />
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`atelier-app theme-${theme} ${dragOver ? 'is-dragover' : ''}`}
      onClick={() => controlsOpen && setControlsOpen(false)}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragOver(false);
      }}
      onDrop={handleStageDrop}
    >
      {/* Top thin progress bar */}
      <div className={`top-progress ${loading ? 'is-active' : ''}`} aria-hidden="true">
        <div style={{ width: `${Math.round(loadRatio * 100)}%` }} />
      </div>

      {/* Stage & PlayCanvas WebGL canvas */}
      <main className="stage-root">
        <div className="stage-canvas-wrap">
          <canvas ref={canvasRef} />
        </div>

        {/* Poster preview crossfade while 3DGS downloads/decodes */}
        {currentLook?.posterUrl && (
          <img
            src={currentLook.posterUrl}
            alt=""
            aria-hidden="true"
            className={`stage-poster ${loading ? '' : 'is-hidden'}`}
          />
        )}

        <div className="stage-vignette" aria-hidden="true" />

        {/* Stage loader indicator */}
        {loading && (
          <div className={`stage-loader ${loadPhase === 'decoding' ? 'is-decoding' : ''}`}>
            <span className="loader-kicker">
              {loadPhase === 'decoding' ? 'DECODING GAUSSIANS' : 'STREAMING 3DGS'}
            </span>
            <div className="loader-title">{currentLook?.title}</div>
            <div className="loader-track">
              <div className="loader-fill" style={{ width: `${Math.round(loadRatio * 100)}%` }} />
            </div>
            <span className="loader-meta">{Math.round(loadRatio * 100)}%</span>
          </div>
        )}

        {/* Load error state */}
        {loadError && !loading && (
          <div className="stage-error">
            <p>模型加载失败：{loadError}</p>
            <button
              type="button"
              onClick={() => {
                retryNonceRef.current += 1;
                setReloadNonce(retryNonceRef.current);
              }}
            >
              <RotateCcw size={14} /> 重试加载
            </button>
          </div>
        )}

        {/* Drag & drop overlay cue */}
        {dragOver && (
          <div className="drop-cue">
            <Box size={32} />
            <strong>松开即可直接预览 .spz / .sog / .ply / .splat</strong>
          </div>
        )}

        {/* Prev / Next arrows */}
        <button
          type="button"
          className="nav-arrow prev"
          onClick={() => selectLook(currentIndex - 1)}
          aria-label="Previous look"
          disabled={looks.length <= 1}
        >
          <ChevronLeft size={20} />
        </button>
        <button
          type="button"
          className="nav-arrow next"
          onClick={() => selectLook(currentIndex + 1)}
          aria-label="Next look"
          disabled={looks.length <= 1}
        >
          <ChevronRight size={20} />
        </button>
      </main>

      {/* Header bar */}
      <header className="atelier-header">
        <div className="header-left">
          <button
            type="button"
            className="brand-btn"
            onClick={() => setGalleryOpen(true)}
            title="打开全系列画廊"
          >
            <span className="brand-wordmark">{catalog.brand}</span>
            <span className="look-counter">
              {String(currentIndex + 1).padStart(2, '0')} / {String(looks.length).padStart(2, '0')}
            </span>
          </button>

          {catalog.creatorUrl && catalog.creatorLabel && (
            <>
              <span className="header-divider" />
              <a
                className="header-x-link"
                href={catalog.creatorUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                {catalog.creatorLabel}
              </a>
            </>
          )}
        </div>

        <div className="header-right">
          {currentLook && (
            <span
              className={`mode-pill ${currentLook.mode === 'full-3d' ? 'is-full3d' : ''}`}
              title={
                currentLook.mode === 'full-3d'
                  ? '全视角 3D：支持自由仰俯与 360° 观察'
                  : '水平环拍：已自动锁定最佳仰俯角范围'
              }
            >
              {currentLook.mode === 'full-3d' ? <Rotate3d size={12} /> : <Box size={12} />}
              <span>{currentLook.mode === 'full-3d' ? '全视角 3D' : '环拍'}</span>
            </span>
          )}

          <button
            type="button"
            className="icon-pill is-accent"
            onClick={() => setStudioOpen(true)}
            title="替换人物图片生成 3DGS / 导入本地模型"
            aria-label="替换人物或导入模型"
          >
            <Plus size={14} />
            <span className="pill-text">生成 / 导入</span>
          </button>

          <button
            type="button"
            className="icon-pill"
            onClick={() => setTheme((t) => (t === 'obsidian' ? 'paper' : 'obsidian'))}
            aria-label="Toggle theme"
            title={theme === 'obsidian' ? '切换画廊暖灰白背景' : '切换黑曜石棚拍背景'}
          >
            {theme === 'obsidian' ? <Sun size={14} /> : <Moon size={14} />}
          </button>

          <button
            type="button"
            className={`icon-pill ${autoRotate ? 'is-active' : ''}`}
            onClick={() => setAutoRotate((v) => !v)}
            aria-label="Toggle auto rotate"
            title={autoRotate ? '暂停微转 (Space)' : '开启优雅微转 (Space)'}
          >
            {autoRotate ? <Pause size={14} /> : <Play size={14} />}
          </button>

          <div className="controls-anchor">
            <button
              type="button"
              className={`icon-pill ${controlsOpen ? 'is-active' : ''}`}
              onClick={(e) => {
                e.stopPropagation();
                setControlsOpen((v) => !v);
              }}
              aria-label="Control settings"
              title="操控设置（滚轮 / 平移 / 缩放）"
            >
              <SlidersHorizontal size={14} />
            </button>
            <ControlsPopover
              open={controlsOpen}
              controls={controls}
              onChange={setControls}
              onClose={() => setControlsOpen(false)}
            />
          </div>

          {showCopyPoseBtn && (
            <button
              type="button"
              className="icon-pill"
              onClick={() => void handleCopyPose()}
              aria-label="Copy current camera pose"
              title="复制当前机位 JSON（仅内网 / 本地调试可见）"
            >
              <Copy size={14} />
            </button>
          )}

          <button
            type="button"
            className="icon-pill"
            onClick={() => setGalleryOpen(true)}
            aria-label="打开全系列画廊"
            title="打开全系列画廊"
          >
            <Grid2x2 size={14} />
          </button>
        </div>
      </header>

      {/* Footer: caption, presets, filmstrip, drag hint */}
      {currentLook && (
        <footer className="atelier-footer">
          <div className="footer-top">
            <div className="look-caption">
              <div className="caption-meta">
                <span className="collection-pill">{currentLook.collectionZh}</span>
                {splatStats && splatStats.splatCount > 0 && (
                  <span className="stat-pill">
                    {(splatStats.splatCount / 1000).toFixed(1)}k splats
                  </span>
                )}
              </div>
              <h1 className="caption-title">
                <span>{currentLook.title}</span>
                <span className="caption-en">{currentLook.titleEn}</span>
              </h1>
              <p className="caption-sub">{currentLook.subtitle}</p>
              {(currentLook.sourceLabel || currentLook.modelEngine) && (
                <p className="caption-sub" style={{ opacity: 0.62, fontSize: 11, marginTop: 4 }}>
                  来源：
                  {currentLook.sourceUrl ? (
                    <a
                      href={currentLook.sourceUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ color: 'inherit', textDecoration: 'underline', textUnderlineOffset: 2 }}
                    >
                      {currentLook.sourceLabel || currentLook.sourceUrl}
                    </a>
                  ) : (
                    currentLook.sourceLabel
                  )}
                  {currentLook.modelEngine ? ` · ${currentLook.modelEngine}` : ''}
                  {currentLook.licenseNote ? ` · ${currentLook.licenseNote}` : ''}
                </p>
              )}
            </div>

            <div className="camera-presets" role="group" aria-label="Camera Presets">
              {currentLook.presets.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className={`preset-btn ${activePresetId === preset.id ? 'is-active' : ''}`}
                  onClick={() => handlePresetClick(preset.id)}
                >
                  {preset.labelZh}
                </button>
              ))}
            </div>
          </div>

          <div className="footer-bottom">
            <div className="filmstrip-wrap">
              <div className="filmstrip">
                {looks.map((look, idx) => (
                  <button
                    key={look.id}
                    type="button"
                    className={`film-thumb ${idx === currentIndex ? 'is-active' : ''}`}
                    onClick={() => selectLook(idx)}
                    title={`${look.number} ${look.title}`}
                  >
                    {look.posterUrl ? (
                      <img src={look.posterUrl} alt={look.title} />
                    ) : (
                      <div className="thumb-fallback">
                        <Box size={14} />
                      </div>
                    )}
                    <span className="thumb-num">{look.number}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="drag-hint">
              <span className="dot" />
              <span>{dragHintText}</span>
            </div>
          </div>
        </footer>
      )}

      {/* Debug / feedback toast */}
      {toast && (
        <div className="debug-toast is-open" role="status">
          <span className="debug-toast-tag">{toast.tag}</span>
          <span>{toast.message}</span>
        </div>
      )}

      {/* Full collection lookbook overlay */}
      <CollectionOverlay
        open={galleryOpen}
        brand={catalog.brand}
        season={catalog.season}
        looks={looks}
        currentIndex={currentIndex}
        onSelect={selectLook}
        onClose={() => setGalleryOpen(false)}
      />

      {/* Photo-to-3DGS generator & local import drawer */}
      <StudioDrawer
        open={studioOpen}
        apiUrl={controls.generatorApiUrl}
        onApiUrlChange={(url) => setControls((prev) => ({ ...prev, generatorApiUrl: url }))}
        existingCount={looks.length}
        looks={looks}
        onAddLook={handleAddLook}
        onExportCatalog={handleExportCatalog}
        onClose={() => setStudioOpen(false)}
      />
    </div>
  );
}
