export type ViewMode = 'full-3d' | 'orbit-360';
export type ThemeMode = 'obsidian' | 'paper';
export type WheelMode = 'zoom' | 'pan';
export type DragMode = 'rotate' | 'pan';
export type OrientationMode = 'y-up' | 'y-down';

export interface CameraPreset {
  id: string;
  label: string;
  labelZh: string;
  yaw: number;
  pitch: number;
  distance: number;
  target: [number, number, number];
  fov?: number;
}

export interface CameraPose {
  yaw: number;
  pitch: number;
  distance: number;
  target: [number, number, number];
  fov: number;
}

export interface LookItem {
  id: string;
  number: string;
  title: string;
  titleEn: string;
  subtitle: string;
  collection: string;
  collectionZh: string;
  mode: ViewMode;
  modelUrl: string;
  posterUrl?: string;
  orientation?: OrientationMode;
  /** Optional: re-centre model on its bounding box and scale largest dimension to this size (scene units) */
  fitSize?: number;
  pitchLimits: [number, number];
  /** Optional horizontal yaw bounds [minDeg, maxDeg] — enables smooth pendulum sway & prevents spinning behind 2.5D single-image splats */
  yawLimits?: [number, number];
  defaultView: CameraPose;
  presets: CameraPreset[];
  legacyIds?: string[];
  /** True for looks imported locally in the browser or freshly generated in this session */
  isLocal?: boolean;
  /** File extension hint for blob URLs whose URL has no extension */
  formatHint?: 'spz' | 'ply' | 'sog' | 'splat';
  /** Optional model metadata badge */
  sourceNote?: string;
  /** Optional provenance / compliance attribution */
  sourceLabel?: string;
  sourceUrl?: string;
  modelEngine?: string;
  licenseNote?: string;
}

export interface CatalogData {
  brand: string;
  subtitle?: string;
  season: string;
  creatorLabel?: string;
  creatorUrl?: string;
  looks: LookItem[];
}

export interface ControlSettings {
  wheelMode: WheelMode;
  dragMode: DragMode;
  zoomSpeed: number;
  allowCloseUp: boolean;
  showDebugPose: boolean;
  generatorApiUrl: string;
}

export interface EngineHealthResponse {
  ok: boolean;
  device: string;
  platform: string;
  vramGb: number | null;
  engines: {
    sharp: boolean;
    trellis: boolean;
    multiviewGs: boolean;
    splatTransform: boolean;
    ffmpeg: boolean;
    colmap: boolean;
  };
  notes: string[];
}

export interface GenerationJob {
  jobId: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  progress: number;
  stage: string;
  log: string;
  engine: string;
  modelUrl?: string;
  posterUrl?: string;
  format?: 'spz' | 'ply' | 'sog';
  error?: string;
}
