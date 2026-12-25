import { RotateCcw, X } from 'lucide-react';
import type { ControlSettings } from '../types/showroom';
import { DEFAULT_CONTROLS } from '../utils/storage';

interface ControlsPopoverProps {
  open: boolean;
  controls: ControlSettings;
  onChange: (next: ControlSettings) => void;
  onClose: () => void;
}

export function ControlsPopover({ open, controls, onChange, onClose }: ControlsPopoverProps) {
  if (!open) return null;

  const update = <K extends keyof ControlSettings>(key: K, value: ControlSettings[K]) => {
    onChange({ ...controls, [key]: value });
  };

  return (
    <div
      className="controls-popover is-open"
      role="dialog"
      aria-label="操控设置"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="popover-head">
        <div>
          <span className="popover-kicker">CONTROLS</span>
          <h3 className="popover-title">操控设置</h3>
        </div>
        <button type="button" className="popover-close" onClick={onClose} aria-label="关闭">
          <X size={15} />
        </button>
      </div>

      <div className="ctrl-row">
        <span className="ctrl-label">滚轮模式</span>
        <div className="seg-group" role="group" aria-label="滚轮模式">
          <button
            type="button"
            className={controls.wheelMode === 'zoom' ? 'is-active' : ''}
            onClick={() => update('wheelMode', 'zoom')}
          >
            缩放
          </button>
          <button
            type="button"
            className={controls.wheelMode === 'pan' ? 'is-active' : ''}
            onClick={() => update('wheelMode', 'pan')}
          >
            移轴
          </button>
        </div>
      </div>

      <div className="ctrl-row">
        <span className="ctrl-label">左键与双指</span>
        <div className="seg-group" role="group" aria-label="平移方式">
          <button
            type="button"
            className={controls.dragMode === 'rotate' ? 'is-active' : ''}
            onClick={() => update('dragMode', 'rotate')}
          >
            左键旋转
          </button>
          <button
            type="button"
            className={controls.dragMode === 'pan' ? 'is-active' : ''}
            onClick={() => update('dragMode', 'pan')}
          >
            左键平移
          </button>
        </div>
      </div>

      <div className="ctrl-slider-row">
        <div className="ctrl-slider-head">
          <span className="ctrl-label">缩放速度</span>
          <span className="ctrl-val">{controls.zoomSpeed.toFixed(2)}×</span>
        </div>
        <input
          type="range"
          min={0.4}
          max={2.5}
          step={0.05}
          value={controls.zoomSpeed}
          onChange={(e) => update('zoomSpeed', Number(e.target.value))}
          aria-label="缩放速度"
        />
      </div>

      <label className="ctrl-toggle-row">
        <span>
          <strong>贴脸查看</strong>
          <small>解除安全距限制，可贴近观察细节</small>
        </span>
        <input
          type="checkbox"
          checked={controls.allowCloseUp}
          onChange={(e) => update('allowCloseUp', e.target.checked)}
        />
      </label>

      <label className="ctrl-toggle-row">
        <span>
          <strong>显示机位复制按钮</strong>
          <small>用于调试与导出 preset JSON（内网/本地默认可见）</small>
        </span>
        <input
          type="checkbox"
          checked={controls.showDebugPose}
          onChange={(e) => update('showDebugPose', e.target.checked)}
        />
      </label>

      <div className="popover-foot">
        <button
          type="button"
          className="ctrl-reset-btn"
          onClick={() =>
            onChange({
              ...DEFAULT_CONTROLS,
              generatorApiUrl: controls.generatorApiUrl,
            })
          }
        >
          <RotateCcw size={13} />
          <span>恢复默认</span>
        </button>
      </div>
    </div>
  );
}
