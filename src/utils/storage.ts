import type { ControlSettings, ThemeMode } from '../types/showroom';

const CONTROLS_KEY = 'atelier_3dgs_controls_v1';
const THEME_KEY = 'atelier_3dgs_theme_v1';

export const DEFAULT_CONTROLS: ControlSettings = {
  wheelMode: 'zoom',
  dragMode: 'rotate',
  zoomSpeed: 1.0,
  allowCloseUp: false,
  showDebugPose: false,
  generatorApiUrl: 'http://127.0.0.1:8788',
};

export function loadControls(): ControlSettings {
  try {
    const raw = window.localStorage.getItem(CONTROLS_KEY);
    if (!raw) return { ...DEFAULT_CONTROLS };
    const parsed = JSON.parse(raw) as Partial<ControlSettings>;
    return {
      wheelMode: parsed.wheelMode === 'pan' ? 'pan' : 'zoom',
      dragMode: parsed.dragMode === 'pan' ? 'pan' : 'rotate',
      zoomSpeed:
        typeof parsed.zoomSpeed === 'number' && Number.isFinite(parsed.zoomSpeed)
          ? Math.min(2.5, Math.max(0.4, parsed.zoomSpeed))
          : 1.0,
      allowCloseUp: Boolean(parsed.allowCloseUp),
      showDebugPose: Boolean(parsed.showDebugPose),
      generatorApiUrl:
        typeof parsed.generatorApiUrl === 'string' && parsed.generatorApiUrl.trim()
          ? parsed.generatorApiUrl.trim().replace(/\/+$/, '')
          : DEFAULT_CONTROLS.generatorApiUrl,
    };
  } catch {
    return { ...DEFAULT_CONTROLS };
  }
}

export function saveControls(controls: ControlSettings): void {
  try {
    window.localStorage.setItem(CONTROLS_KEY, JSON.stringify(controls));
  } catch {
    // ignore storage quota / privacy mode errors
  }
}

export function loadTheme(): ThemeMode {
  try {
    const saved = window.localStorage.getItem(THEME_KEY);
    if (saved === 'paper' || saved === 'obsidian') return saved;
  } catch {
    // ignore
  }
  return 'obsidian';
}

export function saveTheme(theme: ThemeMode): void {
  try {
    window.localStorage.setItem(THEME_KEY, theme);
  } catch {
    // ignore
  }
}

export function isLocalOrDebugEnvironment(): boolean {
  const host = window.location.hostname;
  const params = new URLSearchParams(window.location.search);
  if (params.get('debug') === '1') return true;
  if (host === 'localhost' || host === '127.0.0.1' || host === '::1') return true;
  if (/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[0-1])\.)/.test(host)) return true;
  return false;
}
