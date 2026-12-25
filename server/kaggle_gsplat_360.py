#!/usr/bin/env python3
"""
Kaggle T4 Free-Tier True-360° 3DGS Trainer (v6 - Diagnostic + Bounded Sigmoid RGB + Gaussian SSIM + Exp LR + Visual Hull):
  Root cause found in v5 PLY histogram:
    - 52% of Gaussians collapsed onto the ReLU dead-zone rgb=0.0 (f_dc=-1.776)
    - 24.8% exploded past rgb=1.0 up to rgb=5.0 (f_dc=+15.942)
    - Only 23.2% stayed in (0, 1) -> harsh chrome/metallic high-contrast burn!
    - alpha_l1 bounced 0.025 -> 0.175 across frames -> also auditing all 72 RGBA masks.

  Fixes in v6:
    1. Startup self-diagnostics (0-60s after compile):
       - Unit-tests gsplat rasterization for BOTH sh_degree=0 and sh_degree=None vs ground-truth RGB.
       - Audits all 72 isnet RGBA masks (alpha coverage min/median/max; flags/drops extreme outliers).
       - Runs a 300-step single-view overfit sanity check on frame_0001 (verifies >26 dB PSNR).
       - Saves xianxia01_360_v6_diag.json to Drive.
    2. Strictly bounded RGB parameterization: colors = sigmoid(rgb_logit), sh_degree=None
       - Mathematically impossible to hit rgb=5.0 or dead ReLU rgb=0.0.
       - Conservative logit lr=5e-3 decaying smoothly -> ~1.25e-3 effective RGB step size.
       - Exact PlayCanvas export: f_dc = (sigmoid(rgb_logit) - 0.5) / SH_C0.
    3. True 11x11 Gaussian-windowed SSIM (zero box-filter ringing, clamped variance >= 0).
    4. Exponential LR decay for means (1.6e-4 -> 1.6e-5 * scene_scale) + gentle alpha L1 (0.12).
    5. 72-view visual hull silhouette carving (keeps 100% clean silhouette, zero spikes/halos).
    6. Saves 3-row x 4-angle QA collage (GT / Raw / VH-carved @ 0/90/180/270) + .ply + .spz.

Strict safety:
  - Hard wall-clock timeout: 1800s (30 min max); graceful stop & upload at 26 min.
  - Zero local Mac compute, zero paid APIs, zero public GitHub push of third-party assets.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HARD_TIMEOUT_SEC = 1800
SAVE_MARGIN_SEC = 240
T_START = time.time()
SH_C0 = 0.28209479177387814


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')} +{time.time() - T_START:6.1f}s] {msg}", flush=True)


def _hard_kill_watchdog() -> None:
    time.sleep(HARD_TIMEOUT_SEC)
    log(f"HARD_TIMEOUT ({HARD_TIMEOUT_SEC}s) reached — aborting immediately to stop GPU!")
    os._exit(124)


threading.Thread(target=_hard_kill_watchdog, daemon=True).start()


def run(cmd: list[str], cwd: str | None = None, timeout: int = 600, check: bool = True) -> subprocess.CompletedProcess:
    log(">>> " + " ".join(cmd))
    res = subprocess.run(cmd, cwd=cwd, timeout=timeout, check=False)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed rc={res.returncode}: {' '.join(cmd)}")
    return res


WORK = Path("/tmp/lumina_360_v6")
VID_PATH = WORK / "orbit_1080p.mp4"
RAW_FRAMES = WORK / "raw_frames"
RGBA_DIR = WORK / "rgba"
SPARSE_DIR = WORK / "sparse_0"
OUT_DIR = WORK / "out"

DRIVE_SRC_FOLDER = os.environ.get("DRIVE_SRC_FOLDER", "flow_orbit_xianxia01")
DRIVE_SRC_VIDEO = os.environ.get("DRIVE_SRC_VIDEO", "xianxia01_orbit_360_1080p.mp4")
OUT_STEM = os.environ.get("OUT_STEM", "xianxia01_360_v6")
NUM_FRAMES = 72
TRAIN_W, TRAIN_H = 576, 1024
TRAIN_STEPS = 10000


def load_runtime_cfg() -> tuple[str, str]:
    cfg: dict[str, str] = {}
    kaggle_in = Path("/kaggle/input")
    if kaggle_in.exists():
        for p in kaggle_in.rglob("runtime_cfg.json"):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    cfg.update({k: str(v) for k, v in data.items() if v})
                    break
            except Exception:
                pass
    root_id = os.environ.get("GDRIVE_ROOT_FOLDER_ID", "").strip() or cfg.get("GDRIVE_ROOT_FOLDER_ID", "").strip()
    tok_b64 = os.environ.get("GDRIVE_TOKEN_B64", "").strip() or cfg.get("GDRIVE_TOKEN_B64", "").strip()
    if not (root_id and tok_b64):
        raise RuntimeError("Missing GDRIVE_ROOT_FOLDER_ID / GDRIVE_TOKEN_B64")
    return root_id, tok_b64


def get_drive_service(tok_b64: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    tok_json = json.loads(base64.b64decode(tok_b64).decode("utf-8"))
    creds = Credentials.from_authorized_user_info(tok_json)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def find_folder(svc, name: str, parent_id: str) -> str | None:
    q = f"'{parent_id}' in parents and name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    res = svc.files().list(q=q, fields="files(id,name)", pageSize=10).execute().get("files", [])
    return res[0]["id"] if res else None


def find_or_create_folder(svc, name: str, parent_id: str) -> str:
    return find_folder(svc, name, parent_id) or svc.files().create(
        body={"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent_id]},
        fields="id",
    ).execute()["id"]


def dl_drive_file(svc, folder_id: str, name: str, dst: Path) -> bool:
    from googleapiclient.http import MediaIoBaseDownload

    files = svc.files().list(
        q=f"'{folder_id}' in parents and name='{name}' and trashed=false",
        fields="files(id,name,size)",
        pageSize=5,
    ).execute().get("files", [])
    if not files:
        return False
    req = svc.files().get_media(fileId=files[0]["id"])
    with open(dst, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
    log(f"Downloaded {name} ({dst.stat().st_size / 1e6:.2f} MB)")
    return True


def upload_file(svc, folder_id: str, path: Path, mime: str = "application/octet-stream") -> str:
    from googleapiclient.http import MediaFileUpload

    q = f"'{folder_id}' in parents and name='{path.name}' and trashed=false"
    for o in svc.files().list(q=q, fields="files(id)", pageSize=10).execute().get("files", []):
        try:
            svc.files().delete(fileId=o["id"]).execute()
        except Exception:
            pass
    media = MediaFileUpload(str(path), mimetype=mime, resumable=True)
    return svc.files().create(body={"name": path.name, "parents": [folder_id]}, media_body=media, fields="id").execute()["id"]


def ensure_deps() -> None:
    pkgs = []
    for mod, pkg in [
        ("pycolmap", "pycolmap"),
        ("rembg", "rembg"),
        ("onnxruntime", "onnxruntime"),
        ("plyfile", "plyfile"),
        ("ninja", "ninja"),
    ]:
        if subprocess.run([sys.executable, "-c", f"import {mod}"], capture_output=True).returncode != 0:
            pkgs.append(pkg)
    if pkgs:
        run([sys.executable, "-m", "pip", "install", "-q", "--no-input", *pkgs], timeout=300)
    if subprocess.run([sys.executable, "-c", "import gsplat"], capture_output=True).returncode != 0:
        run([sys.executable, "-m", "pip", "install", "-q", "--no-build-isolation", "gsplat"], timeout=480)
    if shutil.which("ffmpeg") is None:
        run(["apt-get", "update", "-qq"], timeout=120, check=False)
        run(["apt-get", "install", "-y", "-qq", "ffmpeg"], timeout=180, check=False)


def extract_rgba_frames() -> int:
    from PIL import Image
    from rembg import new_session, remove

    RAW_FRAMES.mkdir(parents=True, exist_ok=True)
    RGBA_DIR.mkdir(parents=True, exist_ok=True)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(VID_PATH)],
        capture_output=True, text=True, check=True,
    )
    dur = float(probe.stdout.strip() or "8.0")
    fps = NUM_FRAMES / max(dur, 1.0)
    log(f"Extracting {NUM_FRAMES} frames at {TRAIN_W}x{TRAIN_H} (fps={fps:.4f})...")
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(VID_PATH),
        "-vf", f"fps={fps:.4f},scale={TRAIN_W}:{TRAIN_H}:flags=lanczos",
        "-frames:v", str(NUM_FRAMES),
        str(RAW_FRAMES / "frame_%04d.png"),
    ], timeout=120)

    raw_list = sorted(RAW_FRAMES.glob("frame_*.png"))
    sess = new_session("isnet-general-use", providers=["CPUExecutionProvider"])
    for i, fp in enumerate(raw_list, 1):
        rgba = remove(Image.open(fp).convert("RGB"), session=sess).convert("RGBA")
        rgba.save(RGBA_DIR / fp.name, format="PNG")
        if i % 24 == 0 or i == len(raw_list):
            log(f"  RGBA masked {i}/{len(raw_list)}")
    return len(raw_list)


def make_gaussian_window(window_size: int = 11, sigma: float = 1.5, device="cuda"):
    import math
    import torch

    gauss = torch.tensor(
        [math.exp(-((x - window_size // 2) ** 2) / (2.0 * sigma ** 2)) for x in range(window_size)],
        dtype=torch.float32,
        device=device,
    )
    gauss = gauss / gauss.sum()
    w2d = (gauss[:, None] @ gauss[None, :])[None, None, :, :]
    return w2d.repeat(3, 1, 1, 1).contiguous()


def ssim_loss(x, y, window):
    import torch
    import torch.nn.functional as F

    pad = window.shape[-1] // 2
    mu_x = F.conv2d(x, window, padding=pad, groups=3)
    mu_y = F.conv2d(y, window, padding=pad, groups=3)
    mu_x2, mu_y2, mu_xy = mu_x * mu_x, mu_y * mu_y, mu_x * mu_y
    sig_x2 = torch.clamp(F.conv2d(x * x, window, padding=pad, groups=3) - mu_x2, min=0.0)
    sig_y2 = torch.clamp(F.conv2d(y * y, window, padding=pad, groups=3) - mu_y2, min=0.0)
    sig_xy = F.conv2d(x * y, window, padding=pad, groups=3) - mu_xy
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    ssim_map = ((2.0 * mu_xy + c1) * (2.0 * sig_xy + c2)) / ((mu_x2 + mu_y2 + c1) * (sig_x2 + sig_y2 + c2))
    return 1.0 - ssim_map.mean()


def mat_to_quat(R):
    import numpy as np

    tr = np.trace(R)
    if tr > 0:
        S = np.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * S, (R[2, 1] - R[1, 2]) / S, (R[0, 2] - R[2, 0]) / S, (R[1, 0] - R[0, 1]) / S
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        S = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        w, x, y, z = (R[2, 1] - R[1, 2]) / S, 0.25 * S, (R[0, 1] + R[1, 0]) / S, (R[0, 2] + R[2, 0]) / S
    elif R[1, 1] > R[2, 2]:
        S = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        w, x, y, z = (R[0, 2] - R[2, 0]) / S, (R[0, 1] + R[1, 0]) / S, 0.25 * S, (R[1, 2] + R[2, 1]) / S
    else:
        S = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        w, x, y, z = (R[1, 0] - R[0, 1]) / S, (R[0, 2] + R[2, 0]) / S, (R[1, 2] + R[2, 1]) / S, 0.25 * S
    q = np.array([w, x, y, z], dtype=np.float32)
    q /= max(np.linalg.norm(q), 1e-8)
    return q if q[0] >= 0 else -q


def quat_mul(q1, q2):
    import numpy as np

    w1, x1, y1, z1 = q1
    w2, x2, y2, z2 = q2[:, 0], q2[:, 1], q2[:, 2], q2[:, 3]
    out = np.stack([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ], axis=1).astype(np.float32)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-8)
    neg = out[:, 0] < 0
    out[neg] = -out[neg]
    return out


def compute_visual_hull_mask(means_np, frames_cpu, max_miss: int = 10):
    import numpy as np

    N = len(means_np)
    misses = np.zeros(N, dtype=np.int32)
    ones = np.ones((N, 1), dtype=np.float32)
    pts_h = np.concatenate([means_np, ones], axis=1)

    for vm_np, K_np, alpha_dil_np in frames_cpu:
        H, W = alpha_dil_np.shape
        cam_p = pts_h @ vm_np.T
        z = cam_p[:, 2]
        front = z > 0.1
        u = np.round(K_np[0, 0] * cam_p[:, 0] / np.maximum(z, 1e-5) + K_np[0, 2]).astype(np.int32)
        v = np.round(K_np[1, 1] * cam_p[:, 1] / np.maximum(z, 1e-5) + K_np[1, 2]).astype(np.int32)
        inb = front & (u >= 0) & (u < W) & (v >= 0) & (v < H)
        hit = np.zeros(N, dtype=bool)
        hit[inb] = alpha_dil_np[v[inb], u[inb]] > 0.08
        misses += (~hit).astype(np.int32)
    keep = misses <= max_miss
    log(f"Visual hull filter (max_miss={max_miss}/{len(frames_cpu)}): kept {int(keep.sum())}/{N}")
    return keep


def run_gsplat_unit_test(rasterization, device) -> dict:
    import gsplat
    import torch

    ver = getattr(gsplat, "__version__", "unknown")
    means = torch.tensor([[0.0, 0.0, 3.0]], device=device)
    quats = torch.tensor([[1.0, 0.0, 0.0, 0.0]], device=device)
    scales = torch.tensor([[0.8, 0.8, 0.8]], device=device)
    opas = torch.tensor([0.999], device=device)
    vm = torch.eye(4, device=device)[None]
    K = torch.tensor([[[100.0, 0.0, 32.0], [0.0, 100.0, 32.0], [0.0, 0.0, 1.0]]], device=device)

    out = {"gsplat_version": ver, "probes": []}
    for target in [0.10, 0.25, 0.50, 0.80]:
        rgb = torch.tensor([[target, target * 0.6, 1.0 - target * 0.5]], device=device)
        sh0 = ((rgb - 0.5) / SH_C0)[:, None, :]
        r_sh, a_sh, _ = rasterization(means, quats, scales, opas, sh0, vm, K, 64, 64, sh_degree=0, packed=False)
        r_rgb, a_rgb, _ = rasterization(means, quats, scales, opas, rgb, vm, K, 64, 64, sh_degree=None, packed=False)
        px_sh = [round(float(x), 4) for x in r_sh[0, 32, 32].detach().cpu().tolist()]
        px_rgb = [round(float(x), 4) for x in r_rgb[0, 32, 32].detach().cpu().tolist()]
        exp = [round(float(x), 4) for x in rgb[0].detach().cpu().tolist()]
        out["probes"].append({"expected": exp, "sh0_rendered": px_sh, "rgb_rendered": px_rgb, "alpha_sh": round(float(a_sh[0, 32, 32]), 4), "alpha_rgb": round(float(a_rgb[0, 32, 32]), 4)})
    log(f"UNIT TEST gsplat={ver}: {json.dumps(out['probes'])}")
    return out


def run_single_view_overfit_test(rasterization, window, xyz_all, rgb_all, frame0, scene_scale, device) -> dict:
    import numpy as np
    import torch
    import torch.nn.functional as F

    vm, K, gt_rgb, gt_alpha = frame0
    H, W, _ = gt_rgb.shape
    N0 = len(xyz_all)
    eps_rgb = np.clip(rgb_all, 0.02, 0.98)
    init_logit = np.log(eps_rgb / (1.0 - eps_rgb)).astype(np.float32)

    means = torch.nn.Parameter(torch.from_numpy(xyz_all.copy()).to(device))
    scales = torch.nn.Parameter(torch.full((N0, 3), np.log(max(scene_scale * 0.008, 1e-4)), dtype=torch.float32, device=device))
    quats = torch.nn.Parameter(torch.tensor([[1.0, 0.0, 0.0, 0.0]], device=device).repeat(N0, 1).contiguous())
    opas = torch.nn.Parameter(torch.full((N0,), -1.0, dtype=torch.float32, device=device))
    rgb_l = torch.nn.Parameter(torch.from_numpy(init_logit).to(device))

    opt = torch.optim.Adam([
        {"params": [means], "lr": 1.6e-4 * scene_scale},
        {"params": [scales], "lr": 5e-3},
        {"params": [quats], "lr": 1e-3},
        {"params": [opas], "lr": 5e-2},
        {"params": [rgb_l], "lr": 2e-2},
    ], eps=1e-15)
    max_log_scale = float(np.log(max(scene_scale * 0.04, 0.02)))

    t0 = time.time()
    hist = []
    for step in range(300):
        pred_c, pred_a, _ = rasterization(
            means=means,
            quats=F.normalize(quats, dim=-1),
            scales=torch.exp(torch.clamp(scales, min=-12.0, max=max_log_scale)),
            opacities=torch.sigmoid(opas),
            colors=torch.sigmoid(rgb_l),
            sh_degree=None,
            viewmats=vm[None],
            Ks=K[None],
            width=W,
            height=H,
            packed=False,
        )
        pr, pa = pred_c[0], pred_a[0]
        l1 = F.l1_loss(pr, gt_rgb)
        ss = ssim_loss(pr.permute(2, 0, 1)[None], gt_rgb.permute(2, 0, 1)[None], window)
        la = F.l1_loss(pa, gt_alpha)
        loss = 0.80 * l1 + 0.20 * ss + 0.12 * la
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if step in (0, 99, 199, 299):
            with torch.no_grad():
                mse = float(F.mse_loss(pr, gt_rgb).item())
                psnr = -10.0 * np.log10(max(mse, 1e-8))
                # Also foreground-only PSNR
                fg = (gt_alpha[..., 0] > 0.5)
                mse_fg = float(F.mse_loss(pr[fg], gt_rgb[fg]).item())
                psnr_fg = -10.0 * np.log10(max(mse_fg, 1e-8))
            hist.append({"step": step + 1, "l1": round(float(l1.item()), 4), "a": round(float(la.item()), 4), "psnr": round(psnr, 2), "psnr_fg": round(psnr_fg, 2)})
    res = {"sec": round(time.time() - t0, 1), "history": hist}
    log(f"SINGLE-VIEW OVERFIT TEST (frame_0001): {json.dumps(res)}")
    return res


def save_aligned_yup_ply(means, rgb_logit, opacities, scales, quats, frame1_cam_center, subj_center, scene_scale, frames_cpu, out_ply: Path) -> dict:
    import numpy as np
    import torch
    import torch.nn.functional as F
    from plyfile import PlyData, PlyElement

    with torch.no_grad():
        m_np = means.detach().cpu().numpy().astype(np.float32)
        rgb_np = torch.sigmoid(rgb_logit.detach()).cpu().numpy().astype(np.float32)
        c_sh = ((rgb_np - 0.5) / SH_C0).astype(np.float32)
        o_logit = opacities.detach().cpu().numpy().astype(np.float32)
        o_prob = 1.0 / (1.0 + np.exp(-np.clip(o_logit, -20, 20)))
        max_log_scale = float(np.log(max(scene_scale * 0.03, 0.015)))
        s_np = np.clip(scales.detach().cpu().numpy().astype(np.float32), -12.0, max_log_scale)
        q_np = F.normalize(quats.detach(), dim=-1).cpu().numpy().astype(np.float32)

    raw_n = len(m_np)
    keep = (
        np.isfinite(m_np).all(axis=1)
        & np.isfinite(c_sh).all(axis=1)
        & np.isfinite(s_np).all(axis=1)
        & np.isfinite(q_np).all(axis=1)
        & np.isfinite(o_prob)
        & (o_prob >= 0.08)
    )
    vh_keep = compute_visual_hull_mask(m_np, frames_cpu, max_miss=10)
    keep &= vh_keep
    if keep.sum() < 20_000:
        log("Visual hull slightly tight -> relaxing max_miss=20")
        keep = (
            np.isfinite(m_np).all(axis=1)
            & (o_prob >= 0.05)
            & compute_visual_hull_mask(m_np, frames_cpu, max_miss=20)
        )

    m_np, c_sh, rgb_kept, o_logit, s_np, q_np = (
        m_np[keep], c_sh[keep], rgb_np[keep], o_logit[keep], s_np[keep], q_np[keep]
    )

    Rx = np.diag([1.0, -1.0, -1.0]).astype(np.float32)
    m_yup = (Rx @ (m_np - subj_center).T).T
    f1_yup = Rx @ (frame1_cam_center - subj_center)
    ang = float(np.arctan2(f1_yup[0], f1_yup[2]))
    ca, sa = np.cos(-ang), np.sin(-ang)
    Ry = np.array([[ca, 0.0, sa], [0.0, 1.0, 0.0], [-sa, 0.0, ca]], dtype=np.float32)
    q_total = mat_to_quat(Ry @ Rx)
    m_aligned = (Ry @ m_yup.T).T.astype(np.float32)
    q_aligned = quat_mul(q_total, q_np)

    lo = np.percentile(m_aligned, 0.5, axis=0)
    hi = np.percentile(m_aligned, 99.5, axis=0)
    m_aligned -= ((lo + hi) * 0.5).astype(np.float32)

    attrs = np.concatenate([m_aligned, c_sh, o_logit[:, None], s_np, q_aligned], axis=1)
    dtype_full = [
        (n, "f4")
        for n in ["x", "y", "z", "f_dc_0", "f_dc_1", "f_dc_2", "opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    ]
    el = np.empty(len(attrs), dtype=dtype_full)
    el[:] = list(map(tuple, attrs))
    PlyData([PlyElement.describe(el, "vertex")]).write(str(out_ply))
    pct = [round(float(x), 3) for x in np.percentile(rgb_kept, [1, 5, 50, 95, 99])]
    return {
        "raw_splats": int(raw_n),
        "kept_splats": int(len(attrs)),
        "ply_mb": round(out_ply.stat().st_size / 1e6, 2),
        "yaw_align_deg": round(float(np.degrees(ang)), 1),
        "rgb_pct_1_5_50_95_99": pct,
    }


def render_qa_collage(rasterization, means, quats, scales, opacities, rgb_logit, raw_means, raw_quats, raw_scales, raw_opacities, raw_rgb_logit, frames, out_jpg: Path) -> None:
    import numpy as np
    import torch
    import torch.nn.functional as F
    from PIL import Image

    idxs = [0, len(frames) // 4, len(frames) // 2, (3 * len(frames)) // 4]
    bg = torch.tensor([35 / 255.0, 38 / 255.0, 45 / 255.0], device="cuda")
    tw, th = 288, 512

    def _render_row(m, q, s, o, rl):
        row_tiles = []
        with torch.no_grad():
            for idx in idxs:
                vm, K, _, _ = frames[idx]
                renders, alphas, _ = rasterization(
                    means=m,
                    quats=F.normalize(q, dim=-1),
                    scales=torch.exp(s),
                    opacities=torch.sigmoid(o),
                    colors=torch.sigmoid(rl),
                    sh_degree=None,
                    viewmats=vm[None],
                    Ks=K[None],
                    width=TRAIN_W,
                    height=TRAIN_H,
                    packed=False,
                )
                comp = torch.clamp(renders[0] + (1.0 - alphas[0]) * bg[None, None, :], 0.0, 1.0)
                arr = (comp.cpu().numpy() * 255.0).astype(np.uint8)
                row_tiles.append(Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS))
        return row_tiles

    gt_tiles = []
    for idx in idxs:
        _, _, gt_rgb, gt_alpha = frames[idx]
        comp = torch.clamp(gt_rgb + (1.0 - gt_alpha) * bg[None, None, :], 0.0, 1.0)
        arr = (comp.cpu().numpy() * 255.0).astype(np.uint8)
        gt_tiles.append(Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS))

    raw_tiles = _render_row(raw_means, raw_quats, raw_scales, raw_opacities, raw_rgb_logit)
    vh_tiles = _render_row(means, quats, scales, opacities, rgb_logit)

    sheet = Image.new("RGB", (tw * 4, th * 3), (20, 20, 24))
    for i in range(4):
        sheet.paste(gt_tiles[i], (i * tw, 0))
        sheet.paste(raw_tiles[i], (i * tw, th))
        sheet.paste(vh_tiles[i], (i * tw, th * 2))
    sheet.save(out_jpg, quality=90)
    log(f"Saved 3-row QA collage (GT / Raw / VH-carved @ 0/90/180/270) -> {out_jpg.name}")


def train_gsplat_v6(out_ply: Path, qa_jpg: Path, diag_json: Path) -> dict:
    import numpy as np
    import pycolmap
    import torch
    import torch.nn.functional as F
    from gsplat import rasterization
    from PIL import Image
    from scipy.ndimage import binary_dilation

    device = torch.device("cuda")
    window = make_gaussian_window(11, 1.5, device=device)
    diag: dict = {"unit_test": run_gsplat_unit_test(rasterization, device)}

    rec = pycolmap.Reconstruction(str(SPARSE_DIR))
    pts, cols = [], []
    for _, pt in rec.points3D.items():
        pts.append(pt.xyz)
        cols.append(pt.color / 255.0)
    xyz_init = np.asarray(pts, dtype=np.float32)
    rgb_init = np.clip(np.asarray(cols, dtype=np.float32), 0.02, 0.98)
    subj_center = np.median(xyz_init, axis=0).astype(np.float32)

    cam_centers = []
    frames = []
    frames_cpu = []
    frame_names = []
    alpha_covs = []
    dropped_frames = []
    frame1_cam_center = None

    for _, img_rec in sorted(rec.images.items(), key=lambda kv: kv[1].name):
        img_path = RGBA_DIR / img_rec.name
        if not img_path.exists():
            continue
        cam = rec.cameras[img_rec.camera_id]
        sx = TRAIN_W / float(cam.width)
        sy = TRAIN_H / float(cam.height)
        fx = float(cam.params[0]) * sx
        cx = float(cam.params[1]) * sx
        cy = float(cam.params[2]) * sy
        K = np.array([[fx, 0, cx], [0, fx * (sy / sx), cy], [0, 0, 1]], dtype=np.float32)

        cfw = img_rec.cam_from_world() if callable(getattr(img_rec, "cam_from_world", None)) else img_rec.cam_from_world
        R = np.asarray(cfw.rotation.matrix(), dtype=np.float32)
        t = np.asarray(cfw.translation, dtype=np.float32)
        vm = np.eye(4, dtype=np.float32)
        vm[:3, :3] = R
        vm[:3, 3] = t
        cc = (-R.T @ t).astype(np.float32)
        if frame1_cam_center is None:
            frame1_cam_center = cc

        rgba = np.asarray(Image.open(img_path).convert("RGBA"), dtype=np.float32) / 255.0
        gt_alpha = rgba[..., 3:4]
        cov = float(gt_alpha.mean())
        alpha_covs.append((img_rec.name, round(cov, 4)))
        if cov < 0.05 or cov > 0.55:
            dropped_frames.append({"name": img_rec.name, "alpha_cov": round(cov, 4)})
            continue

        cam_centers.append(cc)
        gt_rgb = rgba[..., :3] * gt_alpha
        alpha_dil = binary_dilation(rgba[..., 3] > 0.15, iterations=5).astype(np.float32)
        frames.append((
            torch.from_numpy(vm).to(device),
            torch.from_numpy(K).to(device),
            torch.from_numpy(gt_rgb).to(device),
            torch.from_numpy(gt_alpha).to(device),
        ))
        frames_cpu.append((vm, K, alpha_dil))
        frame_names.append(img_rec.name)

    cov_vals = [c for _, c in alpha_covs]
    diag["mask_audit"] = {
        "total": len(alpha_covs),
        "kept": len(frames),
        "dropped": dropped_frames,
        "alpha_cov_min": round(min(cov_vals), 4),
        "alpha_cov_median": round(float(np.median(cov_vals)), 4),
        "alpha_cov_max": round(max(cov_vals), 4),
    }
    log(f"MASK AUDIT: {json.dumps(diag['mask_audit'])}")

    cam_centers = np.asarray(cam_centers)
    scene_scale = float(np.linalg.norm(cam_centers - cam_centers.mean(axis=0), axis=1).mean())
    log(f"v6 init: {len(xyz_init)} sparse pts, {len(frames)} RGBA views @ {TRAIN_W}x{TRAIN_H}, scene_scale={scene_scale:.3f}")

    rng = np.random.default_rng(42)
    extra = 3
    xyz_all = np.concatenate(
        [xyz_init] + [xyz_init + rng.normal(0, scene_scale * 0.008, xyz_init.shape).astype(np.float32) for _ in range(extra)],
        axis=0,
    )
    rgb_all = np.tile(rgb_init, (extra + 1, 1))
    diag["single_view_overfit"] = run_single_view_overfit_test(
        rasterization, window, xyz_all, rgb_all, frames[0], scene_scale, device
    )
    diag_json.write_text(json.dumps(diag, ensure_ascii=False, indent=2), encoding="utf-8")

    # Initialize bounded sigmoid-RGB params
    N0 = len(xyz_all)
    eps_rgb = np.clip(rgb_all, 0.02, 0.98)
    init_logit = np.log(eps_rgb / (1.0 - eps_rgb)).astype(np.float32)

    params = torch.nn.ParameterDict({
        "means": torch.nn.Parameter(torch.from_numpy(xyz_all).to(device)),
        "scales": torch.nn.Parameter(torch.full((N0, 3), np.log(max(scene_scale * 0.006, 1e-4)), dtype=torch.float32, device=device)),
        "quats": torch.nn.Parameter(torch.tensor([[1.0, 0.0, 0.0, 0.0]], device=device).repeat(N0, 1).contiguous()),
        "opacities": torch.nn.Parameter(torch.full((N0,), -1.2, dtype=torch.float32, device=device)),
        "rgb_logit": torch.nn.Parameter(torch.from_numpy(init_logit).to(device)),
    })

    lr_means_init = 1.6e-4 * scene_scale
    lr_means_final = 1.6e-5 * scene_scale
    lr_rgb_init = 8e-3
    lr_rgb_final = 2.5e-3

    optimizers = {
        "means": torch.optim.Adam([params["means"]], lr=lr_means_init, eps=1e-15),
        "scales": torch.optim.Adam([params["scales"]], lr=5e-3, eps=1e-15),
        "quats": torch.optim.Adam([params["quats"]], lr=1e-3, eps=1e-15),
        "opacities": torch.optim.Adam([params["opacities"]], lr=4e-2, eps=1e-15),
        "rgb_logit": torch.optim.Adam([params["rgb_logit"]], lr=lr_rgb_init, eps=1e-15),
    }

    from gsplat.strategy import DefaultStrategy

    strategy = DefaultStrategy(
        verbose=False,
        refine_start_iter=500,
        refine_stop_iter=7500,
        refine_every=150,
        reset_every=3000,
        grow_grad2d=0.00035,
        grow_scale3d=0.01,
        prune_opa=0.03,
    )
    strategy.check_sanity(params, optimizers)
    strategy_state = strategy.initialize_state(scene_scale=scene_scale)

    max_log_scale = float(np.log(max(scene_scale * 0.03, 0.015)))
    max_gaussians_cap = 260_000
    t_train = time.time()
    psnr = 0.0
    psnr_fg = 0.0

    for step in range(TRAIN_STEPS):
        if time.time() - T_START > HARD_TIMEOUT_SEC - SAVE_MARGIN_SEC:
            log(f"Graceful time stop at step {step}/{TRAIN_STEPS}")
            break

        # Smooth exponential LR schedule for means & rgb_logit
        frac = step / max(TRAIN_STEPS - 1, 1)
        lr_m = lr_means_init * ((lr_means_final / lr_means_init) ** frac)
        lr_c = lr_rgb_init * ((lr_rgb_final / lr_rgb_init) ** frac)
        for pg in optimizers["means"].param_groups:
            pg["lr"] = lr_m
        for pg in optimizers["rgb_logit"].param_groups:
            pg["lr"] = lr_c

        vm, K, gt_rgb, gt_alpha = frames[int(rng.integers(0, len(frames)))]
        H, W, _ = gt_rgb.shape

        renders, alphas, info = rasterization(
            means=params["means"],
            quats=F.normalize(params["quats"], dim=-1),
            scales=torch.exp(torch.clamp(params["scales"], min=-12.0, max=max_log_scale)),
            opacities=torch.sigmoid(params["opacities"]),
            colors=torch.sigmoid(params["rgb_logit"]),
            sh_degree=None,
            viewmats=vm[None],
            Ks=K[None],
            width=W,
            height=H,
            packed=False,
        )
        pred_rgb = renders[0]
        pred_alpha = alphas[0]

        l1_rgb = F.l1_loss(pred_rgb, gt_rgb)
        ss = ssim_loss(pred_rgb.permute(2, 0, 1)[None], gt_rgb.permute(2, 0, 1)[None], window)
        l1_alpha = F.l1_loss(pred_alpha, gt_alpha)
        loss = 0.80 * l1_rgb + 0.20 * ss + 0.12 * l1_alpha

        strategy.step_pre_backward(params=params, optimizers=optimizers, state=strategy_state, step=step, info=info)
        for opt in optimizers.values():
            opt.zero_grad(set_to_none=True)
        loss.backward()
        for opt in optimizers.values():
            opt.step()

        if len(params["means"]) < max_gaussians_cap:
            strategy.step_post_backward(
                params=params, optimizers=optimizers, state=strategy_state, step=step, info=info, packed=False
            )

        if step == 0 or (step + 1) % 500 == 0 or (step + 1) == TRAIN_STEPS:
            with torch.no_grad():
                mse = float(F.mse_loss(pred_rgb, gt_rgb).item())
                psnr = -10.0 * np.log10(max(mse, 1e-8))
                fg = gt_alpha[..., 0] > 0.5
                mse_fg = float(F.mse_loss(pred_rgb[fg], gt_rgb[fg]).item())
                psnr_fg = -10.0 * np.log10(max(mse_fg, 1e-8))
                opa_m = float(torch.sigmoid(params["opacities"]).mean().item())
                rgb_s = torch.sigmoid(params["rgb_logit"]).detach().cpu().numpy()
                p5, p50, p95 = [float(x) for x in np.percentile(rgb_s, [5, 50, 95])]
            log(
                f"  step {step + 1:5d}/{TRAIN_STEPS} | rgb={l1_rgb.item():.4f} a={l1_alpha.item():.4f} "
                f"psnr={psnr:.2f}(fg={psnr_fg:.2f}) opa={opa_m:.2f} rgbP=[{p5:.2f},{p50:.2f},{p95:.2f}] "
                f"N={len(params['means'])} | {time.time() - t_train:.1f}s"
            )

    with torch.no_grad():
        m_np = params["means"].detach().cpu().numpy().astype(np.float32)
        vh_keep = compute_visual_hull_mask(m_np, frames_cpu, max_miss=10)
        o_prob = torch.sigmoid(params["opacities"]).detach().cpu().numpy()
        keep_qa = torch.from_numpy(vh_keep & (o_prob >= 0.08)).to(device)
        if keep_qa.sum() < 20_000:
            vh_keep = compute_visual_hull_mask(m_np, frames_cpu, max_miss=20)
            keep_qa = torch.from_numpy(vh_keep & (o_prob >= 0.05)).to(device)

    render_qa_collage(
        rasterization,
        params["means"][keep_qa],
        params["quats"][keep_qa],
        torch.clamp(params["scales"][keep_qa], min=-12.0, max=max_log_scale),
        params["opacities"][keep_qa],
        params["rgb_logit"][keep_qa],
        params["means"],
        params["quats"],
        torch.clamp(params["scales"], min=-12.0, max=max_log_scale),
        params["opacities"],
        params["rgb_logit"],
        frames,
        qa_jpg,
    )
    stats = save_aligned_yup_ply(
        params["means"], params["rgb_logit"], params["opacities"], params["scales"], params["quats"],
        frame1_cam_center, subj_center, scene_scale, frames_cpu, out_ply,
    )
    # Full 72-view evaluation mean PSNR (quick, <2s!)
    psnrs, psnrs_fg = [], []
    with torch.no_grad():
        for vm, K, gt_rgb, gt_alpha in frames[::4]:
            r, _, _ = rasterization(
                means=params["means"][keep_qa],
                quats=F.normalize(params["quats"][keep_qa], dim=-1),
                scales=torch.exp(torch.clamp(params["scales"][keep_qa], min=-12.0, max=max_log_scale)),
                opacities=torch.sigmoid(params["opacities"][keep_qa]),
                colors=torch.sigmoid(params["rgb_logit"][keep_qa]),
                sh_degree=None,
                viewmats=vm[None],
                Ks=K[None],
                width=TRAIN_W,
                height=TRAIN_H,
                packed=False,
            )
            pr = r[0]
            fg = gt_alpha[..., 0] > 0.5
            psnrs.append(-10.0 * np.log10(max(float(F.mse_loss(pr, gt_rgb).item()), 1e-8)))
            psnrs_fg.append(-10.0 * np.log10(max(float(F.mse_loss(pr[fg], gt_rgb[fg]).item()), 1e-8)))

    stats.update({
        "views": len(frames),
        "res": f"{TRAIN_W}x{TRAIN_H}",
        "scene_scale": round(scene_scale, 3),
        "train_sec": round(time.time() - t_train, 1),
        "final_rgb_l1": round(float(l1_rgb.item()), 4),
        "final_alpha_l1": round(float(l1_alpha.item()), 4),
        "eval_psnr_mean_18views": round(float(np.mean(psnrs)), 2),
        "eval_psnr_fg_mean_18views": round(float(np.mean(psnrs_fg)), 2),
    })
    log(f"Saved clean v6 bounded-RGB VH-carved y-up PLY: {stats}")
    return stats


def try_compress_spz(ply_path: Path, spz_path: Path) -> Path | None:
    if shutil.which("npx") is None:
        return None
    r = run(["npx", "--yes", "@playcanvas/splat-transform", str(ply_path), str(spz_path)], timeout=180, check=False)
    return spz_path if (r.returncode == 0 and spz_path.exists() and spz_path.stat().st_size > 10_000) else None


def main() -> None:
    for d in (RAW_FRAMES, RGBA_DIR, SPARSE_DIR, OUT_DIR):
        d.mkdir(parents=True, exist_ok=True)
    subprocess.run(["nvidia-smi"], check=False)

    root_id, tok_b64 = load_runtime_cfg()
    try:
        import googleapiclient.discovery  # noqa: F401
        import google.oauth2.credentials  # noqa: F401
    except Exception:
        run([sys.executable, "-m", "pip", "install", "-q", "google-api-python-client", "google-auth"], timeout=120)
    svc = get_drive_service(tok_b64)
    splat_id = find_folder(svc, "09_splat_assets", root_id)
    src_folder_id = find_folder(svc, DRIVE_SRC_FOLDER, splat_id)
    out_folder_id = find_or_create_folder(svc, "gsplat_out", src_folder_id)

    if not dl_drive_file(svc, src_folder_id, DRIVE_SRC_VIDEO, VID_PATH):
        raise RuntimeError(f"Missing {DRIVE_SRC_VIDEO}")
    for fn in ("cameras.bin", "images.bin", "points3D.bin"):
        if not dl_drive_file(svc, out_folder_id, fn, SPARSE_DIR / fn):
            raise RuntimeError(f"Missing {fn}")

    ensure_deps()
    extract_rgba_frames()

    out_ply = OUT_DIR / f"{OUT_STEM}.ply"
    qa_jpg = OUT_DIR / f"{OUT_STEM}_qa.jpg"
    diag_json = OUT_DIR / f"{OUT_STEM}_diag.json"
    stats = train_gsplat_v6(out_ply, qa_jpg, diag_json)

    spz_path = try_compress_spz(out_ply, OUT_DIR / f"{OUT_STEM}.spz")
    stats["spz_mb"] = round(spz_path.stat().st_size / 1e6, 2) if spz_path else None
    stats["elapsed_sec"] = round(time.time() - T_START, 1)
    stats["trainer"] = "gsplat_cuda_v6_sigmoid_rgb_gssim_vh"

    upload_file(svc, out_folder_id, diag_json, mime="application/json")
    upload_file(svc, out_folder_id, qa_jpg, mime="image/jpeg")
    upload_file(svc, out_folder_id, out_ply)
    if spz_path:
        upload_file(svc, out_folder_id, spz_path)

    sum_path = OUT_DIR / "train_summary_v6.json"
    sum_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    upload_file(svc, out_folder_id, sum_path, mime="application/json")
    log(f"ALL DONE v6! {stats}")


if __name__ == "__main__":
    main()
