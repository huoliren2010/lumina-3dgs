import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  Download,
  ImagePlus,
  Loader2,
  RefreshCw,
  Upload,
  AlertTriangle,
  X,
} from 'lucide-react';
import type {
  EngineHealthResponse,
  GenerationJob,
  LookItem,
  OrientationMode,
  ViewMode,
} from '../types/showroom';
import { formatBytes, inferSplatFormat, slugifyId } from '../utils/url';

interface StudioDrawerProps {
  open: boolean;
  apiUrl: string;
  onApiUrlChange: (url: string) => void;
  existingCount: number;
  looks: LookItem[];
  onAddLook: (look: LookItem) => void;
  onExportCatalog: () => void;
  onClose: () => void;
}

type StudioTab = 'generate' | 'import';

export function StudioDrawer({
  open,
  apiUrl,
  onApiUrlChange,
  existingCount,
  looks,
  onAddLook,
  onExportCatalog,
  onClose,
}: StudioDrawerProps) {
  const [tab, setTab] = useState<StudioTab>('generate');

  // Shared metadata for new look
  const [title, setTitle] = useState('自定义造型');
  const [titleEn, setTitleEn] = useState('Custom Look');
  const [collectionZh, setCollectionZh] = useState('自定义');
  const [mode, setMode] = useState<ViewMode>('full-3d');
  const [orientation, setOrientation] = useState<OrientationMode>('y-down');

  // Local import state
  const [splatFile, setSplatFile] = useState<File | null>(null);
  const [posterFile, setPosterFile] = useState<File | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  // Photo-to-3DGS generation state
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [engine, setEngine] = useState<'sharp' | 'trellis'>('trellis');
  const [health, setHealth] = useState<EngineHealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);

  const checkHealth = useCallback(async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      const base = apiUrl.replace(/\/+$/, '');
      const res = await fetch(`${base}/api/health`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as EngineHealthResponse;
      setHealth(data);
    } catch {
      setHealth(null);
      setHealthError('未检测到本地/远程生成服务（不影响直接使用「导入已有模型」）。');
    } finally {
      setHealthLoading(false);
    }
  }, [apiUrl]);

  useEffect(() => {
    if (open && tab === 'generate') {
      void checkHealth();
    }
  }, [open, tab, checkHealth]);

  useEffect(() => {
    if (!photoFile) {
      setPhotoPreview(null);
      return;
    }
    const url = URL.createObjectURL(photoFile);
    setPhotoPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photoFile]);

  // Poll active generation job
  useEffect(() => {
    if (!job || job.status === 'done' || job.status === 'failed') return;
    const base = apiUrl.replace(/\/+$/, '');
    const timer = window.setInterval(async () => {
      try {
        const res = await fetch(`${base}/api/jobs/${job.jobId}`);
        if (!res.ok) return;
        const next = (await res.json()) as GenerationJob;
        setJob(next);
        if (next.status === 'done' && next.modelUrl) {
          const num = String(existingCount + 1).padStart(2, '0');
          const id = `${slugifyId(titleEn || title)}-${next.jobId.slice(-4)}`;
          const modelAbs = next.modelUrl.startsWith('http') ? next.modelUrl : `${base}${next.modelUrl}`;
          const posterAbs = next.posterUrl
            ? next.posterUrl.startsWith('http')
              ? next.posterUrl
              : `${base}${next.posterUrl}`
            : undefined;
          onAddLook({
            id,
            number: num,
            title: title.trim() || `新生成造型 ${num}`,
            titleEn: titleEn.trim() || `Generated Look ${num}`,
            subtitle: `由 ${next.engine.toUpperCase()} 从人物图片自动生成`,
            collection: 'Custom',
            collectionZh: collectionZh.trim() || '自定义',
            mode,
            modelUrl: modelAbs,
            posterUrl: posterAbs,
            orientation,
            pitchLimits: mode === 'orbit-360' ? [-14, 24] : [-36, 76],
            defaultView: { yaw: 0, pitch: 4, distance: 3.9, target: [0, 0, 0], fov: 28 },
            presets: [
              { id: 'full', label: 'Full Look', labelZh: '全景', yaw: 0, pitch: 4, distance: 3.9, target: [0, 0, 0] },
              { id: 'portrait', label: 'Portrait', labelZh: '近颜', yaw: 0, pitch: 6, distance: 1.7, target: [0, 0.45, 0] },
              { id: 'back', label: 'Back', labelZh: '背面', yaw: 180, pitch: 6, distance: 3.9, target: [0, 0, 0] },
            ],
            isLocal: true,
            formatHint: next.format || 'ply',
          });
          onClose();
        }
      } catch {
        // transient network error; retry next tick
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [job, apiUrl, existingCount, title, titleEn, collectionZh, mode, orientation, onAddLook, onClose]);

  if (!open) return null;

  const handleImportSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setImportError(null);
    if (!splatFile) {
      setImportError('请先选择一个 .spz / .sog / .ply / .splat 文件');
      return;
    }
    const fmt = inferSplatFormat(splatFile.name);
    const modelUrl = URL.createObjectURL(splatFile);
    const posterUrl = posterFile ? URL.createObjectURL(posterFile) : undefined;
    const num = String(existingCount + 1).padStart(2, '0');
    const cleanName = splatFile.name.replace(/\.(spz|sog|ply|splat)$/i, '');
    const id = `${slugifyId(titleEn !== 'Custom Look' ? titleEn : cleanName)}-${Date.now().toString(36).slice(-4)}`;

    onAddLook({
      id,
      number: num,
      title: title.trim() || cleanName,
      titleEn: titleEn.trim() || cleanName,
      subtitle: `本地导入 · ${fmt.toUpperCase()} (${formatBytes(splatFile.size)})`,
      collection: 'Custom',
      collectionZh: collectionZh.trim() || '自定义',
      mode,
      modelUrl,
      posterUrl,
      orientation,
      pitchLimits: mode === 'orbit-360' ? [-14, 24] : [-36, 76],
      defaultView: { yaw: 0, pitch: 5, distance: 3.9, target: [0, 0, 0], fov: 28 },
      presets: [
        { id: 'full', label: 'Full Look', labelZh: '全景', yaw: 0, pitch: 5, distance: 3.9, target: [0, 0, 0] },
        { id: 'portrait', label: 'Portrait', labelZh: '近颜', yaw: 0, pitch: 6, distance: 1.7, target: [0, 0.45, 0] },
        { id: 'back', label: 'Back', labelZh: '背面', yaw: 180, pitch: 6, distance: 3.9, target: [0, 0, 0] },
      ],
      isLocal: true,
      formatHint: fmt,
    });
    setSplatFile(null);
    setPosterFile(null);
    onClose();
  };

  const handleGenerateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenError(null);
    if (!photoFile) {
      setGenError('请先上传一张人物图片（推荐白底/透明底全身或半身照）');
      return;
    }

    setSubmitting(true);
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(new Error('读取图片失败'));
        reader.readAsDataURL(photoFile);
      });

      const base = apiUrl.replace(/\/+$/, '');
      const res = await fetch(`${base}/api/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          engine,
          filename: photoFile.name,
          imageBase64: dataUrl,
          title,
          collection: collectionZh,
          mode,
        }),
      });
      const payload = await res.json();
      if (!res.ok) {
        setGenError(payload.error || `启动失败 (HTTP ${res.status})`);
        if (payload.health) setHealth(payload.health);
        return;
      }
      setJob(payload as GenerationJob);
    } catch {
      setGenError('无法连接到生成后端。请先运行 `npm run server`（本地）或在 Colab 启动生成脚本。');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="studio-backdrop" role="dialog" aria-modal="true" aria-label="生成或导入造型" onClick={onClose}>
      <div className="studio-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="studio-head">
          <div>
            <span className="collection-kicker">STUDIO WORKSPACE</span>
            <h2 className="studio-title">替换人物 / 导入 3DGS</h2>
          </div>
          <button type="button" className="close-btn" onClick={onClose} aria-label="关闭">
            <X size={18} />
          </button>
        </div>

        <div className="studio-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'generate'}
            className={tab === 'generate' ? 'is-active' : ''}
            onClick={() => setTab('generate')}
          >
            <ImagePlus size={14} /> 人物图片生成 3DGS
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'import'}
            className={tab === 'import' ? 'is-active' : ''}
            onClick={() => setTab('import')}
          >
            <Upload size={14} /> 导入已有模型
          </button>
        </div>

        <div className="studio-body">
          <div className="studio-meta-grid">
            <label className="studio-field">
              <span>中文标题</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="如：绯红旗袍" />
            </label>
            <label className="studio-field">
              <span>英文标题</span>
              <input value={titleEn} onChange={(e) => setTitleEn(e.target.value)} placeholder="Crimson Qipao" />
            </label>
            <label className="studio-field">
              <span>系列分类</span>
              <input value={collectionZh} onChange={(e) => setCollectionZh(e.target.value)} placeholder="新中式旗袍" />
            </label>
            <label className="studio-field">
              <span>视角模式</span>
              <select value={mode} onChange={(e) => setMode(e.target.value as ViewMode)}>
                <option value="full-3d">全视角 3D (full-3d)</option>
                <option value="orbit-360">水平环拍 (orbit-360)</option>
              </select>
            </label>
          </div>

          <div className="studio-orient-row">
            <span>坐标系朝向：</span>
            <button
              type="button"
              className={orientation === 'y-up' ? 'is-active' : ''}
              onClick={() => setOrientation('y-up')}
            >
              Y-Up（标准）
            </button>
            <button
              type="button"
              className={orientation === 'y-down' ? 'is-active' : ''}
              onClick={() => setOrientation('y-down')}
            >
              Y-Down（SHARP / COLMAP）
            </button>
          </div>

          {tab === 'generate' ? (
            <form className="studio-form" onSubmit={handleGenerateSubmit}>
              <div className="studio-api-bar">
                <label className="studio-field grow">
                  <span>生成后端 API 地址（本地或 Colab 隧道）</span>
                  <input
                    value={apiUrl}
                    onChange={(e) => onApiUrlChange(e.target.value)}
                    placeholder="http://127.0.0.1:8788"
                  />
                </label>
                <button type="button" className="studio-ping-btn" onClick={() => void checkHealth()} disabled={healthLoading}>
                  <RefreshCw size={13} className={healthLoading ? 'spin' : ''} />
                  检测环境
                </button>
              </div>

              <div className="studio-health-card">
                <div className="health-title">
                  <Cpu size={14} />
                  {health ? (
                    <span>
                      已连接 · {health.device}
                      {health.vramGb ? ` (${health.vramGb} GB VRAM)` : ''}
                    </span>
                  ) : (
                    <span>{healthError || '点击「检测环境」查看本地 GPU 与引擎状态'}</span>
                  )}
                </div>
                {health && (
                  <div className="health-badges">
                    <span className={health.engines.trellis ? 'ok' : 'off'}>TRELLIS: {health.engines.trellis ? '就绪' : '未配置'}</span>
                    <span className={health.engines.sharp ? 'ok' : 'off'}>ml-sharp: {health.engines.sharp ? '就绪' : '未安装'}</span>
                    <span className={health.engines.splatTransform ? 'ok' : 'off'}>SPZ压缩: {health.engines.splatTransform ? '就绪' : '跳过'}</span>
                  </div>
                )}
              </div>

              <div className="engine-cards">
                <button
                  type="button"
                  className={`engine-card ${engine === 'trellis' ? 'is-active' : ''}`}
                  onClick={() => setEngine('trellis')}
                >
                  <strong>TRELLIS（推荐 · 360°）</strong>
                  <small>MIT 可商用 · 单图生成真 360° 高斯。需 NVIDIA GPU ≥16–24GB（如 Colab L4/A100/4090）。</small>
                </button>
                <button
                  type="button"
                  className={`engine-card ${engine === 'sharp' ? 'is-active' : ''}`}
                  onClick={() => setEngine('sharp')}
                >
                  <strong>Apple ml-sharp（极速）</strong>
                  <small>&lt;1 秒生成空间 3DGS（支持 M3 MPS），适合正面/小幅环拍；注意为非商用研究许可。</small>
                </button>
              </div>

              <label className="studio-dropzone">
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={(e) => setPhotoFile(e.target.files?.[0] ?? null)}
                />
                {photoPreview ? (
                  <div className="drop-preview">
                    <img src={photoPreview} alt="preview" />
                    <span>{photoFile?.name} ({photoFile ? formatBytes(photoFile.size) : ''})</span>
                  </div>
                ) : (
                  <>
                    <ImagePlus size={22} />
                    <strong>点击选择人物图片（PNG / JPG / WebP）</strong>
                    <span>建议使用透明底或纯色背景的高清全身像以获得干净抠图效果</span>
                  </>
                )}
              </label>

              {job && (
                <div className={`studio-job ${job.status}`}>
                  <div className="studio-job-head">
                    {job.status === 'running' || job.status === 'queued' ? (
                      <Loader2 size={14} className="spin" />
                    ) : job.status === 'done' ? (
                      <CheckCircle2 size={14} />
                    ) : (
                      <AlertTriangle size={14} />
                    )}
                    <span>{job.stage}</span>
                  </div>
                  <div className="loader-track">
                    <div className="loader-fill" style={{ width: `${job.progress}%` }} />
                  </div>
                  {job.error && <p className="studio-err">{job.error}</p>}
                </div>
              )}

              {genError && <p className="studio-err">{genError}</p>}

              <div className="studio-actions">
                <button type="submit" className="studio-primary-btn" disabled={submitting || !photoFile}>
                  {submitting ? <Loader2 size={15} className="spin" /> : <ImagePlus size={15} />}
                  <span>{submitting ? '正在提交...' : '开始生成 3DGS'}</span>
                </button>
              </div>
            </form>
          ) : (
            <form className="studio-form" onSubmit={handleImportSubmit}>
              <label className="studio-dropzone">
                <input
                  type="file"
                  accept=".spz,.sog,.ply,.splat"
                  onChange={(e) => setSplatFile(e.target.files?.[0] ?? null)}
                />
                <Upload size={22} />
                <strong>{splatFile ? `${splatFile.name} (${formatBytes(splatFile.size)})` : '选择或拖入 .spz / .sog / .ply / .splat 文件'}</strong>
                <span>100% 浏览器本地渲染，无需上传服务器、无需显卡驱动安装</span>
              </label>

              <label className="studio-dropzone is-compact">
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={(e) => setPosterFile(e.target.files?.[0] ?? null)}
                />
                <ImagePlus size={18} />
                <span>{posterFile ? `封面图：${posterFile.name}` : '可选：同时附带一张封面预览图 (Poster JPG/PNG)'}</span>
              </label>

              {importError && <p className="studio-err">{importError}</p>}

              <div className="studio-actions">
                <button type="submit" className="studio-primary-btn" disabled={!splatFile}>
                  <Upload size={15} />
                  <span>立即载入展厅预览</span>
                </button>
              </div>
            </form>
          )}

          <div className="studio-footer-tip">
            <span>当前展厅共 {looks.length} 个造型。调整好机位后可一键导出最新配置：</span>
            <button type="button" className="studio-ping-btn" onClick={onExportCatalog}>
              <Download size={13} /> 导出 catalog.json
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
