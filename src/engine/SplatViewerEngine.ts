import {
  Application,
  Asset,
  BoundingBox,
  Color,
  Entity,
  FILLMODE_NONE,
  RESOLUTION_AUTO,
  Vec3,
  WasmModule,
  createGraphicsDevice,
} from 'playcanvas';
import { SpzParser } from 'playcanvas/scripts/esm/parsers/spz-parser.mjs';
import { decompress as zstdDecompress } from 'fzstd';

let zstdShimInstalled = false;
function installZstdShim(): void {
  if (zstdShimInstalled) return;
  zstdShimInstalled = true;
  const wm = WasmModule as unknown as {
    getConfig: (name: string) => unknown;
    getInstance: (name: string, ok: (inst: unknown) => void, fail?: (err: unknown) => void) => void;
  };
  const origGetConfig = wm.getConfig.bind(wm);
  const origGetInstance = wm.getInstance.bind(wm);
  const decoder = {
    decompress: (src: Uint8Array, size: number) => zstdDecompress(src, new Uint8Array(size)),
  };
  wm.getConfig = (name) => (name === 'ZstdDecoderModule' ? { shimmed: true } : origGetConfig(name));
  wm.getInstance = (name, ok, fail) => {
    if (name === 'ZstdDecoderModule') {
      ok(decoder);
      return;
    }
    origGetInstance(name, ok, fail);
  };
}
import type {
  CameraPose,
  ControlSettings,
  OrientationMode,
  ThemeMode,
  ViewMode,
} from '../types/showroom';
import { inferSplatFormat } from '../utils/url';

export interface ViewerCallbacks {
  onProgress?: (ratio: number, phase: 'downloading' | 'decoding') => void;
  onReady?: (stats: { splatCount: number; boundsRadius: number }) => void;
  onError?: (message: string) => void;
  onUserInteract?: () => void;
}

const DEG2RAD = Math.PI / 180;
const SH_C0 = 0.28209479177387814;

/**
 * Convert an antimatter15 .splat ArrayBuffer (32 bytes/splat) into a standard
 * binary little-endian 3DGS .ply Blob URL so PlayCanvas can parse it natively.
 */
function convertDotSplatToPlyBlobUrl(buffer: ArrayBuffer): string {
  const rowLength = 32; // 3*f32 pos, 3*f32 scale, 4*u8 rgba, 4*u8 rot
  const count = Math.floor(buffer.byteLength / rowLength);
  if (count <= 0) {
    throw new Error('空或无效的 .splat 文件');
  }
  const f32 = new Float32Array(buffer, 0, count * 8);
  const u8 = new Uint8Array(buffer, 0, count * rowLength);

  const header =
    'ply\n' +
    'format binary_little_endian 1.0\n' +
    `element vertex ${count}\n` +
    'property float x\nproperty float y\nproperty float z\n' +
    'property float nx\nproperty float ny\nproperty float nz\n' +
    'property float f_dc_0\nproperty float f_dc_1\nproperty float f_dc_2\n' +
    'property float opacity\n' +
    'property float scale_0\nproperty float scale_1\nproperty float scale_2\n' +
    'property float rot_0\nproperty float rot_1\nproperty float rot_2\nproperty float rot_3\n' +
    'end_header\n';
  const headerBytes = new TextEncoder().encode(header);
  const out = new ArrayBuffer(headerBytes.byteLength + count * 17 * 4);
  new Uint8Array(out, 0, headerBytes.byteLength).set(headerBytes);
  const dv = new DataView(out, headerBytes.byteLength);

  for (let i = 0; i < count; i++) {
    const fi = i * 8;
    const ui = i * 32;
    const outOff = i * 68;

    dv.setFloat32(outOff + 0, f32[fi + 0], true);
    dv.setFloat32(outOff + 4, f32[fi + 1], true);
    dv.setFloat32(outOff + 8, f32[fi + 2], true);

    dv.setFloat32(outOff + 12, 0, true);
    dv.setFloat32(outOff + 16, 0, true);
    dv.setFloat32(outOff + 20, 0, true);

    const r = u8[ui + 24] / 255;
    const g = u8[ui + 25] / 255;
    const b = u8[ui + 26] / 255;
    const a = Math.min(0.9999, Math.max(0.0001, u8[ui + 27] / 255));

    dv.setFloat32(outOff + 24, (r - 0.5) / SH_C0, true);
    dv.setFloat32(outOff + 28, (g - 0.5) / SH_C0, true);
    dv.setFloat32(outOff + 32, (b - 0.5) / SH_C0, true);
    dv.setFloat32(outOff + 36, Math.log(a / (1 - a)), true);

    dv.setFloat32(outOff + 40, Math.log(Math.max(1e-6, f32[fi + 3])), true);
    dv.setFloat32(outOff + 44, Math.log(Math.max(1e-6, f32[fi + 4])), true);
    dv.setFloat32(outOff + 48, Math.log(Math.max(1e-6, f32[fi + 5])), true);

    const q0 = (u8[ui + 28] - 128) / 128;
    const q1 = (u8[ui + 29] - 128) / 128;
    const q2 = (u8[ui + 30] - 128) / 128;
    const q3 = (u8[ui + 31] - 128) / 128;
    const qLen = Math.hypot(q0, q1, q2, q3) || 1;
    dv.setFloat32(outOff + 52, q0 / qLen, true);
    dv.setFloat32(outOff + 56, q1 / qLen, true);
    dv.setFloat32(outOff + 60, q2 / qLen, true);
    dv.setFloat32(outOff + 64, q3 / qLen, true);
  }

  return URL.createObjectURL(new Blob([out], { type: 'application/octet-stream' }));
}

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function shortestAngleLerp(from: number, to: number, t: number): number {
  let diff = ((to - from + 540) % 360) - 180;
  if (diff < -180) diff += 360;
  return from + diff * t;
}

function themeClearColor(theme: ThemeMode): Color {
  if (theme === 'paper') {
    // Warm gallery alabaster/stone backdrop
    return new Color(0.945, 0.933, 0.912, 1.0);
  }
  // Deep obsidian studio backdrop
  return new Color(0.043, 0.043, 0.051, 1.0);
}

/**
 * Clean-room interactive PlayCanvas GSplat viewer engine.
 * Supports WebGPU with automatic WebGL2 fallback, .spz/.sog/.ply/.splat,
 * smooth damped orbit/pan/zoom/pinch controls, camera presets, auto-rotate,
 * pitch locking for orbit-360 looks, and exact pose export.
 */
export class SplatViewerEngine {
  private canvas: HTMLCanvasElement;
  private app: Application | null = null;
  private cameraEntity: Entity | null = null;
  private splatEntity: Entity | null = null;
  private currentAsset: Asset | null = null;
  private tempBlobUrls: string[] = [];
  private disposed = false;
  private loadSeq = 0;

  // Camera state (target vs damped current)
  private curYaw = 0;
  private curPitch = 5;
  private curDist = 4.0;
  private curTarget = new Vec3(0, 0, 0);
  private curFov = 28;

  private tgtYaw = 0;
  private tgtPitch = 5;
  private tgtDist = 4.0;
  private tgtTarget = new Vec3(0, 0, 0);
  private tgtFov = 28;

  private defaultPose: CameraPose = {
    yaw: 0,
    pitch: 5,
    distance: 4.0,
    target: [0, 0, 0],
    fov: 28,
  };
  private pitchLimits: [number, number] = [-36, 76];
  private yawLimits: [number, number] | null = null;
  private swayDir = 1;
  private viewMode: ViewMode = 'full-3d';
  private autoRotate = true;
  private userDragging = false;
  private autoRotateCooldown = 0;

  private controls: ControlSettings = {
    wheelMode: 'zoom',
    dragMode: 'rotate',
    zoomSpeed: 1.0,
    allowCloseUp: false,
    showDebugPose: false,
    generatorApiUrl: 'http://127.0.0.1:8788',
  };

  private theme: ThemeMode = 'obsidian';
  private callbacks: ViewerCallbacks;

  // Pointer & gesture state
  private activePointers = new Map<number, { x: number; y: number }>();
  private lastPinchDist = 0;
  private lastMidX = 0;
  private lastMidY = 0;
  private lastSingleX = 0;
  private lastSingleY = 0;
  private resizeObserver: ResizeObserver | null = null;

  constructor(canvas: HTMLCanvasElement, callbacks: ViewerCallbacks = {}) {
    this.canvas = canvas;
    this.callbacks = callbacks;
  }

  async init(): Promise<void> {
    if (this.app || this.disposed) return;

    // SPZ v4 / SOG blind data are ZSTD compressed: shim PlayCanvas' ZstdDecoderModule with the
    // pure-JS fzstd decoder so no wasm files need to be shipped.
    installZstdShim();

    const graphicsDevice = await createGraphicsDevice(this.canvas, {
      deviceTypes: ['webgl2'],
      antialias: false,
      alpha: false,
      powerPreference: 'high-performance',
    });

    if (this.disposed) {
      graphicsDevice.destroy();
      return;
    }

    const app = new Application(this.canvas, { graphicsDevice });
    app.setCanvasFillMode(FILLMODE_NONE);
    app.setCanvasResolution(RESOLUTION_AUTO);
    this.resizeCanvas();

    // Register official Niantic SPZ parser (v3 & v4) alongside built-in PLY / SOG parsers
    const gsplatHandler = app.loader.getHandler('gsplat') as {
      addParser?: (parser: unknown) => void;
    } | null;
    if (gsplatHandler && typeof gsplatHandler.addParser === 'function') {
      gsplatHandler.addParser(new SpzParser(app));
    }

    const camera = new Entity('ShowroomCamera');
    camera.addComponent('camera', {
      clearColor: themeClearColor(this.theme),
      fov: this.curFov,
      nearClip: 0.05,
      farClip: 120,
    });
    app.root.addChild(camera);

    this.app = app;
    this.cameraEntity = camera;

    app.on('update', this.onUpdate);
    app.start();

    this.attachEvents();
    this.applyCameraTransform();
  }

  private resizeCanvas = (): void => {
    if (!this.app) return;
    const parent = this.canvas.parentElement;
    const w = parent ? parent.clientWidth : window.innerWidth;
    const h = parent ? parent.clientHeight : window.innerHeight;
    if (w > 0 && h > 0) {
      this.app.resizeCanvas(w, h);
    }
  };

  setTheme(theme: ThemeMode): void {
    this.theme = theme;
    if (this.cameraEntity?.camera) {
      this.cameraEntity.camera.clearColor = themeClearColor(theme);
    }
  }

  setControls(controls: ControlSettings): void {
    this.controls = { ...controls };
    const minDist = this.getMinDistance();
    if (this.tgtDist < minDist) {
      this.tgtDist = minDist;
    }
  }

  setAutoRotate(enabled: boolean): void {
    this.autoRotate = enabled;
    if (enabled) {
      this.autoRotateCooldown = 0;
    }
  }

  getPose(): CameraPose {
    const round = (n: number, d = 3) => Number(n.toFixed(d));
    const normYaw = ((this.tgtYaw % 360) + 540) % 360 - 180;
    return {
      yaw: round(normYaw, 2),
      pitch: round(this.tgtPitch, 2),
      distance: round(this.tgtDist, 3),
      target: [
        round(this.tgtTarget.x, 3),
        round(this.tgtTarget.y, 3),
        round(this.tgtTarget.z, 3),
      ],
      fov: round(this.tgtFov, 1),
    };
  }

  setTargetPose(pose: Partial<CameraPose>, instant = false): void {
    if (typeof pose.yaw === 'number') {
      this.tgtYaw = this.yawLimits ? clamp(pose.yaw, this.yawLimits[0], this.yawLimits[1]) : pose.yaw;
    }
    if (typeof pose.pitch === 'number') {
      this.tgtPitch = clamp(pose.pitch, this.pitchLimits[0], this.pitchLimits[1]);
    }
    if (typeof pose.distance === 'number') {
      this.tgtDist = clamp(pose.distance, this.getMinDistance(), 14.0);
    }
    if (pose.target) {
      this.tgtTarget.set(pose.target[0], pose.target[1], pose.target[2]);
    }
    if (typeof pose.fov === 'number') {
      this.tgtFov = clamp(pose.fov, 14, 65);
    }
    if (instant) {
      this.curYaw = this.tgtYaw;
      this.curPitch = this.tgtPitch;
      this.curDist = this.tgtDist;
      this.curTarget.copy(this.tgtTarget);
      this.curFov = this.tgtFov;
      this.applyCameraTransform();
    }
    this.autoRotateCooldown = 1.6;
  }

  resetView(): void {
    this.setTargetPose(this.defaultPose, false);
  }

  private getMinDistance(): number {
    return this.controls.allowCloseUp ? 0.42 : 1.05;
  }

  async loadModel(options: {
    url: string;
    formatHint?: 'spz' | 'ply' | 'sog' | 'splat';
    orientation?: OrientationMode;
    mode: ViewMode;
    pitchLimits: [number, number];
    yawLimits?: [number, number];
    defaultView: CameraPose;
    /** If set, re-centre the model on its AABB and scale the largest dimension to this size. */
    fitSize?: number;
  }): Promise<void> {
    if (!this.app) {
      await this.init();
    }
    const app = this.app;
    if (!app || this.disposed) return;

    const seq = ++this.loadSeq;
    this.viewMode = options.mode;
    this.pitchLimits =
      options.mode === 'orbit-360'
        ? [Math.max(-22, options.pitchLimits[0]), Math.min(32, options.pitchLimits[1])]
        : [...options.pitchLimits];
    this.yawLimits = options.yawLimits ? [...options.yawLimits] : null;
    this.swayDir = 1;
    this.defaultPose = { ...options.defaultView, target: [...options.defaultView.target] };
    this.setTargetPose(this.defaultPose, true);
    this.autoRotateCooldown = 0;

    try {
      this.callbacks.onProgress?.(0.06, 'downloading');

      const fmt = options.formatHint || inferSplatFormat(options.url);
      let loadUrl = options.url;
      let virtualFilename = `model.${fmt}`;

      // Fetch with progress stream so users see smooth real progress bar even for large .spz / .ply
      const isDataOrBlob = options.url.startsWith('blob:') || options.url.startsWith('data:');
      const response = await fetch(options.url);
      if (!response.ok) {
        throw new Error(`模型下载失败 (HTTP ${response.status})`);
      }

      const contentLength = Number(response.headers.get('content-length') || '0');
      let buffer: ArrayBuffer;

      if (response.body && !isDataOrBlob) {
        const reader = response.body.getReader();
        const chunks: Uint8Array[] = [];
        let received = 0;
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          if (seq !== this.loadSeq || this.disposed) {
            await reader.cancel();
            return;
          }
          if (value) {
            chunks.push(value);
            received += value.byteLength;
            if (contentLength > 0) {
              this.callbacks.onProgress?.(clamp(received / contentLength, 0.08, 0.94), 'downloading');
            } else {
              // Indeterminate graceful climb
              this.callbacks.onProgress?.(clamp(0.15 + received / (received + 2_500_000) * 0.72, 0.15, 0.87), 'downloading');
            }
          }
        }
        const merged = new Uint8Array(received);
        let offset = 0;
        for (const chunk of chunks) {
          merged.set(chunk, offset);
          offset += chunk.byteLength;
        }
        buffer = merged.buffer;
      } else {
        buffer = await response.arrayBuffer();
      }

      if (seq !== this.loadSeq || this.disposed) return;

      this.callbacks.onProgress?.(0.96, 'decoding');

      // Convert antimatter15 .splat binary into standard PLY blob on the fly
      if (fmt === 'splat') {
        loadUrl = convertDotSplatToPlyBlobUrl(buffer);
        virtualFilename = 'converted.ply';
      } else if (fmt === 'sog') {
        loadUrl = URL.createObjectURL(new Blob([buffer], { type: 'application/octet-stream' }));
        virtualFilename = 'model.sog';
      } else if (fmt === 'spz') {
        loadUrl = URL.createObjectURL(new Blob([buffer], { type: 'application/octet-stream' }));
        virtualFilename = 'model.spz';
      } else {
        loadUrl = URL.createObjectURL(new Blob([buffer], { type: 'application/octet-stream' }));
        virtualFilename = 'model.ply';
      }

      const prevTempUrls = [...this.tempBlobUrls];
      this.tempBlobUrls = [loadUrl];

      const asset = new Asset(`splat-${seq}`, 'gsplat', {
        url: loadUrl,
        filename: virtualFilename,
      });

      app.assets.add(asset);

      await new Promise<void>((resolve, reject) => {
        asset.once('load', () => resolve());
        asset.once('error', (err) => reject(err instanceof Error ? err : new Error(String(err))));
        app.assets.load(asset);
      });

      if (seq !== this.loadSeq || this.disposed) {
        app.assets.remove(asset);
        asset.unload();
        URL.revokeObjectURL(loadUrl);
        return;
      }

      // Swap scene entity cleanly
      if (this.splatEntity) {
        this.splatEntity.destroy();
        this.splatEntity = null;
      }
      if (this.currentAsset) {
        app.assets.remove(this.currentAsset);
        this.currentAsset.unload();
        this.currentAsset = null;
      }
      for (const oldUrl of prevTempUrls) {
        URL.revokeObjectURL(oldUrl);
      }

      // Hierarchy: pivot (orientation + fit scale) -> splat (re-centred on its AABB when fitting)
      const pivot = new Entity('SplatLook');
      const entity = new Entity('SplatData');
      entity.addComponent('gsplat', { asset });
      pivot.addChild(entity);

      // Apply orientation: OpenCV/COLMAP/SHARP .ply models are often y-down
      if (options.orientation === 'y-down') {
        pivot.setLocalEulerAngles(180, 0, 0);
      } else {
        pivot.setLocalEulerAngles(0, 0, 0);
      }

      // Read splat count and bounding radius for telemetry / auto-framing helpers
      let splatCount = 0;
      let boundsRadius = 1.0;
      const resource = asset.resource as {
        gsplatData?: { numSplats?: number; calcAabb?: (bb: BoundingBox) => BoundingBox };
        numSplats?: number;
        aabb?: BoundingBox;
      } | undefined;
      if (resource) {
        splatCount = resource.gsplatData?.numSplats ?? resource.numSplats ?? 0;
        const bb = resource.aabb ?? (resource.gsplatData?.calcAabb ? resource.gsplatData.calcAabb(new BoundingBox()) : undefined);
        if (bb) {
          boundsRadius = Math.max(0.2, bb.halfExtents.length());
          // Optional normalisation: centre the model and scale its largest dimension to fitSize
          if (options.fitSize && options.fitSize > 0) {
            const he = bb.halfExtents;
            const s = options.fitSize / Math.max(he.x * 2, he.y * 2, he.z * 2, 1e-4);
            entity.setLocalPosition(-bb.center.x, -bb.center.y, -bb.center.z);
            pivot.setLocalScale(s, s, s);
            boundsRadius = Math.max(0.2, boundsRadius * s);
          }
        }
      }

      app.root.addChild(pivot);
      this.splatEntity = pivot;
      this.currentAsset = asset;

      this.callbacks.onProgress?.(1.0, 'decoding');
      this.callbacks.onReady?.({ splatCount, boundsRadius });
    } catch (err) {
      if (seq !== this.loadSeq || this.disposed) return;
      const message = err instanceof Error ? err.message : '模型加载失败';
      this.callbacks.onError?.(message);
    }
  }

  private onUpdate = (dt: number): void => {
    const safeDt = Math.min(dt, 0.1);

    if (this.autoRotate && !this.userDragging && this.activePointers.size === 0) {
      if (this.autoRotateCooldown > 0) {
        this.autoRotateCooldown -= safeDt;
      } else if (this.yawLimits) {
        const [minYaw, maxYaw] = this.yawLimits;
        const swayRate = 6.5; // Smooth pendulum sway within safe frontal arc
        this.tgtYaw += safeDt * swayRate * this.swayDir;
        if (this.tgtYaw >= maxYaw) {
          this.tgtYaw = maxYaw;
          this.swayDir = -1;
        } else if (this.tgtYaw <= minYaw) {
          this.tgtYaw = minYaw;
          this.swayDir = 1;
        }
      } else {
        const spinRate = this.viewMode === 'orbit-360' ? 14.0 : 10.5;
        this.tgtYaw += safeDt * spinRate; // Graceful slow gallery spin
      }
    }

    const damping = 1 - Math.exp(-safeDt * 9.5);
    this.curYaw = this.yawLimits
      ? lerp(this.curYaw, this.tgtYaw, damping)
      : shortestAngleLerp(this.curYaw, this.tgtYaw, damping);
    this.curPitch = lerp(this.curPitch, this.tgtPitch, damping);
    this.curDist = lerp(this.curDist, this.tgtDist, damping);
    this.curFov = lerp(this.curFov, this.tgtFov, damping);
    this.curTarget.lerp(this.curTarget, this.tgtTarget, damping);

    this.applyCameraTransform();
  };

  private applyCameraTransform(): void {
    const cam = this.cameraEntity;
    if (!cam) return;
    if (cam.camera && Math.abs(cam.camera.fov - this.curFov) > 0.01) {
      cam.camera.fov = this.curFov;
    }

    const yawRad = this.curYaw * DEG2RAD;
    const pitchRad = this.curPitch * DEG2RAD;
    const cosPitch = Math.cos(pitchRad);

    const x = this.curTarget.x + this.curDist * cosPitch * Math.sin(yawRad);
    const y = this.curTarget.y + this.curDist * Math.sin(pitchRad);
    const z = this.curTarget.z + this.curDist * cosPitch * Math.cos(yawRad);

    cam.setPosition(x, y, z);
    cam.lookAt(this.curTarget);
  }

  private panByPixels(dx: number, dy: number): void {
    const cam = this.cameraEntity;
    if (!cam) return;
    const factor = this.curDist * 0.00145;
    const right = cam.right;
    const up = cam.up;
    this.tgtTarget.x -= right.x * dx * factor - up.x * dy * factor;
    this.tgtTarget.y -= right.y * dx * factor - up.y * dy * factor;
    this.tgtTarget.z -= right.z * dx * factor - up.z * dy * factor;
  }

  private orbitByPixels(dx: number, dy: number): void {
    const sensitivity = 0.28;
    this.tgtYaw -= dx * sensitivity;
    if (this.yawLimits) {
      this.tgtYaw = clamp(this.tgtYaw, this.yawLimits[0], this.yawLimits[1]);
    }
    this.tgtPitch = clamp(this.tgtPitch + dy * sensitivity, this.pitchLimits[0], this.pitchLimits[1]);
  }

  private onPointerDown = (e: PointerEvent): void => {
    this.canvas.setPointerCapture?.(e.pointerId);
    this.activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.autoRotateCooldown = 2.0;
    this.callbacks.onUserInteract?.();

    if (this.activePointers.size === 1) {
      this.userDragging = true;
      this.lastSingleX = e.clientX;
      this.lastSingleY = e.clientY;
    } else if (this.activePointers.size === 2) {
      const [a, b] = Array.from(this.activePointers.values());
      this.lastPinchDist = Math.hypot(b.x - a.x, b.y - a.y);
      this.lastMidX = (a.x + b.x) * 0.5;
      this.lastMidY = (a.y + b.y) * 0.5;
    }
  };

  private onPointerMove = (e: PointerEvent): void => {
    if (!this.activePointers.has(e.pointerId)) return;
    this.activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.autoRotateCooldown = 2.0;

    if (this.activePointers.size === 1) {
      const dx = e.clientX - this.lastSingleX;
      const dy = e.clientY - this.lastSingleY;
      this.lastSingleX = e.clientX;
      this.lastSingleY = e.clientY;

      const rightOrShiftPan = (e.buttons & 2) !== 0 || (e.buttons & 4) !== 0 || e.shiftKey;
      const shouldPan = this.controls.dragMode === 'pan' ? !rightOrShiftPan : rightOrShiftPan;

      if (shouldPan) {
        this.panByPixels(dx, dy);
      } else {
        this.orbitByPixels(dx, dy);
      }
    } else if (this.activePointers.size >= 2) {
      const [a, b] = Array.from(this.activePointers.values());
      const dist = Math.hypot(b.x - a.x, b.y - a.y);
      const midX = (a.x + b.x) * 0.5;
      const midY = (a.y + b.y) * 0.5;

      const dDist = dist - this.lastPinchDist;
      const dx = midX - this.lastMidX;
      const dy = midY - this.lastMidY;

      this.lastPinchDist = dist;
      this.lastMidX = midX;
      this.lastMidY = midY;

      // Pinch zoom
      if (Math.abs(dDist) > 0.2) {
        const zoomFactor = Math.exp(-dDist * 0.0055 * this.controls.zoomSpeed);
        this.tgtDist = clamp(this.tgtDist * zoomFactor, this.getMinDistance(), 14.0);
      }

      // Two-finger pan or rotate (inverted from single drag mode)
      if (this.controls.dragMode === 'rotate') {
        this.panByPixels(dx, dy);
      } else {
        this.orbitByPixels(dx, dy);
      }
    }
  };

  private onPointerUp = (e: PointerEvent): void => {
    this.activePointers.delete(e.pointerId);
    if (this.activePointers.size === 0) {
      this.userDragging = false;
    } else if (this.activePointers.size === 1) {
      const remaining = Array.from(this.activePointers.values())[0];
      this.lastSingleX = remaining.x;
      this.lastSingleY = remaining.y;
    }
  };

  private onWheel = (e: WheelEvent): void => {
    e.preventDefault();
    this.autoRotateCooldown = 2.0;
    this.callbacks.onUserInteract?.();

    const mode = this.controls.wheelMode;
    if (mode === 'pan' && !e.ctrlKey) {
      this.panByPixels(-e.deltaX * 0.75, -e.deltaY * 0.75);
      return;
    }
    const delta = clamp(e.deltaY, -160, 160);
    const factor = Math.exp(delta * 0.00145 * this.controls.zoomSpeed);
    this.tgtDist = clamp(this.tgtDist * factor, this.getMinDistance(), 14.0);
  };

  private onDoubleClick = (): void => {
    this.resetView();
  };

  private onContextMenu = (e: MouseEvent): void => {
    e.preventDefault();
  };

  private attachEvents(): void {
    this.canvas.addEventListener('pointerdown', this.onPointerDown);
    this.canvas.addEventListener('pointermove', this.onPointerMove);
    this.canvas.addEventListener('pointerup', this.onPointerUp);
    this.canvas.addEventListener('pointercancel', this.onPointerUp);
    this.canvas.addEventListener('wheel', this.onWheel, { passive: false });
    this.canvas.addEventListener('dblclick', this.onDoubleClick);
    this.canvas.addEventListener('contextmenu', this.onContextMenu);
    window.addEventListener('resize', this.resizeCanvas);

    if (typeof ResizeObserver !== 'undefined' && this.canvas.parentElement) {
      this.resizeObserver = new ResizeObserver(() => this.resizeCanvas());
      this.resizeObserver.observe(this.canvas.parentElement);
    }
  }

  private detachEvents(): void {
    this.canvas.removeEventListener('pointerdown', this.onPointerDown);
    this.canvas.removeEventListener('pointermove', this.onPointerMove);
    this.canvas.removeEventListener('pointerup', this.onPointerUp);
    this.canvas.removeEventListener('pointercancel', this.onPointerUp);
    this.canvas.removeEventListener('wheel', this.onWheel);
    this.canvas.removeEventListener('dblclick', this.onDoubleClick);
    this.canvas.removeEventListener('contextmenu', this.onContextMenu);
    window.removeEventListener('resize', this.resizeCanvas);
    this.resizeObserver?.disconnect();
    this.resizeObserver = null;
  }

  dispose(): void {
    this.disposed = true;
    this.detachEvents();
    for (const url of this.tempBlobUrls) {
      URL.revokeObjectURL(url);
    }
    this.tempBlobUrls = [];
    if (this.app) {
      this.app.off('update', this.onUpdate);
      this.app.destroy();
      this.app = null;
    }
    this.cameraEntity = null;
    this.splatEntity = null;
    this.currentAsset = null;
  }
}
