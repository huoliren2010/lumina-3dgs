#!/usr/bin/env python3
"""
Generate 4 original, dense, silky couture 3D Gaussian Splat (.ply) demo assets
and matching studio poster JPEGs for ATELIER 3DGS Showroom.

Uses realistic fashion mannequin proportions, continuous smooth neck-to-head
sculpting, anisotropic surface-tangent Gaussian disks, soft studio three-point
shading with silk/velvet sheen, and a soft Gaussian splat poster renderer.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

SH_C0 = 0.28209479177387814
ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "public" / "models"
POSTERS_DIR = ROOT / "public" / "posters"
CATALOG_PATH = ROOT / "public" / "catalog.json"


def normalize(v: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), eps)


def quat_from_z_to_normals(normals: np.ndarray) -> np.ndarray:
    """Unit quaternions (w, x, y, z) rotating local +Z to surface normal."""
    n = normalize(normals.astype(np.float32))
    z = np.zeros_like(n)
    z[:, 2] = 1.0
    dot = np.sum(z * n, axis=-1)
    q = np.zeros((len(n), 4), dtype=np.float32)
    q[:, 0] = 1.0 + dot
    q[:, 1:] = np.cross(z, n)
    opp = dot < -0.9995
    if np.any(opp):
        q[opp] = np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32)
    return normalize(q)


def estimate_normals_from_grid(pts: np.ndarray) -> np.ndarray:
    dy = np.gradient(pts, axis=0)
    dt = np.roll(pts, -1, axis=1) - np.roll(pts, 1, axis=1)
    n = normalize(np.cross(dt, dy))
    center_xz = pts.copy()
    center_xz[:, :, 1] = 0.0
    dots = np.sum(n * center_xz, axis=-1, keepdims=True)
    if np.mean(dots) < 0.0:
        n = -n
    return n


def apply_studio_shading(
    base_rgb: np.ndarray,
    pos: np.ndarray,
    normals: np.ndarray,
    sheen: float = 0.28,
    sheen_color: tuple[float, float, float] = (1.0, 0.96, 0.90),
    ao: np.ndarray | None = None,
    rim_strength: float = 0.34,
) -> np.ndarray:
    n = normalize(normals)
    l_key = normalize(np.array([0.48, 0.58, 0.65], dtype=np.float32))
    l_fill = normalize(np.array([-0.68, 0.22, 0.48], dtype=np.float32))
    l_rim = normalize(np.array([0.08, 0.42, -0.90], dtype=np.float32))
    v = normalize(np.array([0.0, 0.12, 4.2], dtype=np.float32)[None, :] - pos)

    ndl_key = np.clip(np.sum(n * l_key, axis=-1), 0.0, 1.0)
    ndl_fill = np.clip(np.sum(n * l_fill, axis=-1), 0.0, 1.0)
    ndl_rim = np.clip(np.sum(n * l_rim, axis=-1), 0.0, 1.0)
    wrap_key = np.power(0.55 + 0.45 * np.sum(n * l_key, axis=-1), 1.35)
    fresnel = np.power(1.0 - np.clip(np.abs(np.sum(n * v, axis=-1)), 0.0, 1.0), 2.2)

    h_vec = normalize(l_key + v)
    spec = np.power(np.clip(np.sum(n * h_vec, axis=-1), 0.0, 1.0), 14.0) * sheen

    light = 0.38 + 0.64 * wrap_key + 0.26 * ndl_fill + 0.24 * ndl_rim
    color = base_rgb * (light[:, None] * np.array([1.02, 1.0, 0.97], dtype=np.float32)[None, :])
    color += (spec + 0.24 * fresnel * ndl_key * sheen)[:, None] * np.array(sheen_color, dtype=np.float32)[None, :]
    color += (rim_strength * fresnel * (0.45 + 0.55 * ndl_rim))[:, None] * np.array([0.96, 0.93, 0.89], dtype=np.float32)[None, :]
    if ao is not None:
        color *= ao[:, None]
    return np.clip(color, 0.02, 0.99).astype(np.float32)


def pack_grid_splats(
    grid_pts: np.ndarray,
    base_rgb_grid: np.ndarray,
    tangent_scale: float = 1.48,
    normal_scale: float = 0.005,
    alpha: float = 0.985,
    sheen: float = 0.30,
    sheen_color: tuple[float, float, float] = (1.0, 0.96, 0.90),
    ao_grid: np.ndarray | None = None,
    rim_strength: float = 0.32,
    rng: np.random.Generator | None = None,
    jitter: float = 0.0018,
) -> dict[str, np.ndarray]:
    normals_grid = estimate_normals_from_grid(grid_pts)
    dy_len = np.linalg.norm(np.gradient(grid_pts, axis=0), axis=-1)
    dt_len = np.linalg.norm(np.roll(grid_pts, -1, axis=1) - grid_pts, axis=-1)

    pts = grid_pts.reshape(-1, 3).astype(np.float32)
    normals = normals_grid.reshape(-1, 3).astype(np.float32)
    rgb = base_rgb_grid.reshape(-1, 3).astype(np.float32)
    ao = ao_grid.reshape(-1).astype(np.float32) if ao_grid is not None else None

    if rng is not None and jitter > 0:
        pts = pts + rng.normal(0.0, jitter, size=pts.shape).astype(np.float32)

    shaded = apply_studio_shading(rgb, pts, normals, sheen=sheen, sheen_color=sheen_color, ao=ao, rim_strength=rim_strength)
    quat = quat_from_z_to_normals(normals)
    s0 = np.clip(dt_len * tangent_scale, 0.008, 0.055).reshape(-1).astype(np.float32)
    s1 = np.clip(dy_len * tangent_scale, 0.008, 0.055).reshape(-1).astype(np.float32)
    s2 = np.full(len(pts), normal_scale, dtype=np.float32)
    return {
        "pos": pts,
        "normals": normals,
        "rgb": shaded,
        "scales": np.stack([s0, s1, s2], axis=-1),
        "opacity": np.full((len(pts), 1), alpha, dtype=np.float32),
        "rot": quat,
    }


def merge_parts(parts: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    return {k: np.concatenate([p[k] for p in parts], axis=0) for k in parts[0].keys()}


def make_smooth_bust_head(rng: np.random.Generator, y_offset: float = 0.0) -> dict[str, np.ndarray]:
    """Smooth continuous sculpted ivory mannequin neck + head with soft chignon bun."""
    ny, nt = 58, 72
    v = np.linspace(0.0, 1.0, ny)
    t = np.linspace(0.0, 2.0 * np.pi, nt, endpoint=False)
    vv, tt = np.meshgrid(v, t, indexing="ij")

    # Continuous profile from collarbone (0.40) to crown (0.82)
    y = 0.40 + vv * 0.42 + y_offset
    # Clean continuous oval porcelain dress-form head & neck (no pointy top, no hair peeking through)
    collar_flare = 0.064 * np.exp(-((vv - 0.0) ** 2) / 0.012)
    neck_r = 0.048
    t_h = np.clip((vv - 0.24) / 0.76, 0.0, 1.0)
    oval = np.sin(t_h * np.pi)
    head_w = 0.082 * np.power(np.clip(oval, 0.0, 1.0), 0.72)
    head_d = 0.095 * np.power(np.clip(oval, 0.0, 1.0), 0.70)

    # Smooth transition between neck and oval cranium
    in_head = np.clip((vv - 0.22) / 0.14, 0.0, 1.0)
    rx = neck_r * (1.0 - in_head) + head_w * in_head + collar_flare
    rz = neck_r * (1.0 - in_head) + head_d * in_head + collar_flare * 0.55

    # Round crown gracefully
    crown_close = np.clip((vv - 0.88) / 0.12, 0.0, 1.0)
    rx *= (1.0 - 0.88 * crown_close * crown_close)
    rz *= (1.0 - 0.88 * crown_close * crown_close)

    # Slight brow/cheek contour at front (+Z)
    face = np.exp(-((np.sin(tt) - 1.0) ** 2) / 0.16) * np.exp(-((vv - 0.58) ** 2) / 0.028)
    rz += 0.008 * face

    x = rx * np.cos(tt)
    z = rz * np.sin(tt) + 0.006 * oval
    pts = np.stack([x, y, z], axis=-1)

    porcelain = np.zeros_like(pts)
    porcelain[..., 0] = 0.90
    porcelain[..., 1] = 0.85
    porcelain[..., 2] = 0.79

    # Refined matte sculpted bronze-ivory couture mannequin head (clean gallery look, zero peeking artifacts)
    rgb = porcelain
    ao = 0.86 + 0.14 * np.clip((vv - 0.08) / 0.26, 0.0, 1.0)
    return pack_grid_splats(pts, rgb, tangent_scale=1.55, alpha=0.995, sheen=0.22, ao_grid=ao, rng=rng, jitter=0.0008)


def make_pedestal_disc(y_base: float = -0.84, radius: float = 0.44) -> dict[str, np.ndarray]:
    nr, nt = 16, 72
    r = np.linspace(0.03, radius, nr)
    t = np.linspace(0.0, 2.0 * np.pi, nt, endpoint=False)
    rr, tt = np.meshgrid(r, t, indexing="ij")
    x = rr * np.cos(tt)
    z = rr * np.sin(tt)
    y = np.full_like(rr, y_base)
    pts = np.stack([x, y, z], axis=-1)
    rim = np.clip((rr - (radius - 0.045)) / 0.035, 0.0, 1.0)[..., None]
    base = np.array([0.09, 0.09, 0.11], dtype=np.float32)
    brass = np.array([0.74, 0.62, 0.42], dtype=np.float32)
    rgb = base * (1.0 - rim) + brass * rim
    return pack_grid_splats(pts, rgb, tangent_scale=1.6, normal_scale=0.005, alpha=0.96, sheen=0.42, rim_strength=0.16)


def make_body(
    ny: int,
    nt: int,
    y_min: float,
    y_max: float,
    profile_fn,
    color_fn,
    alpha: float = 0.99,
    sheen: float = 0.34,
    sheen_color: tuple[float, float, float] = (1.0, 0.96, 0.90),
    rim_strength: float = 0.34,
    rng: np.random.Generator | None = None,
) -> dict[str, np.ndarray]:
    v = np.linspace(0.0, 1.0, ny)
    t = np.linspace(0.0, 2.0 * np.pi, nt, endpoint=False)
    vv, tt = np.meshgrid(v, t, indexing="ij")
    y = y_min + vv * (y_max - y_min)
    rx, rz, dr, z_off, ao = profile_fn(vv, tt)
    x = (rx + dr) * np.cos(tt)
    z = (rz + dr) * np.sin(tt) + z_off
    pts = np.stack([x, y, z], axis=-1)
    rgb = color_fn(vv, tt, dr)
    return pack_grid_splats(
        pts, rgb, tangent_scale=1.55, normal_scale=0.0055, alpha=alpha,
        sheen=sheen, sheen_color=sheen_color, ao_grid=ao, rim_strength=rim_strength, rng=rng, jitter=0.0018
    )


def make_sleeve(side: float, color_rgb: tuple[float, float, float], radius: float = 0.068, y0: float = 0.25, y1: float = 0.42, x_off: float = 0.20, rng=None):
    ny, nt = 28, 42
    v = np.linspace(0.0, 1.0, ny)
    t = np.linspace(0.0, 2.0 * np.pi, nt, endpoint=False)
    vv, tt = np.meshgrid(v, t, indexing="ij")
    r = radius * np.power(np.sin(vv * np.pi), 0.78)
    x = side * (x_off + 0.025 * np.sin(vv * np.pi)) + r * np.cos(tt)
    y = y0 + vv * (y1 - y0)
    z = r * np.sin(tt)
    pts = np.stack([x, y, z], axis=-1)
    rgb = np.broadcast_to(np.array(color_rgb, dtype=np.float32), pts.shape).copy()
    return pack_grid_splats(pts, rgb, tangent_scale=1.55, alpha=0.98, sheen=0.40, rng=rng, jitter=0.0012)


def build_look_champagne(rng: np.random.Generator) -> dict[str, np.ndarray]:
    def profile(v, t):
        hem = 0.27 * np.power(np.clip(1.0 - v / 0.62, 0.0, 1.0), 1.38)
        waist = -0.062 * np.exp(-((v - 0.65) ** 2) / 0.010)
        hip = 0.044 * np.exp(-((v - 0.50) ** 2) / 0.014)
        bust = 0.056 * np.exp(-((v - 0.82) ** 2) / 0.010) * (0.55 + 0.55 * np.clip(np.sin(t), 0.0, 1.0))
        shoulder = 0.042 * np.exp(-((v - 0.94) ** 2) / 0.007)
        rx = 0.145 + hem + waist + hip + shoulder
        rz = 0.105 + hem * 0.82 + waist * 0.65 + hip * 0.78 + bust + shoulder * 0.22
        pleats = 0.018 * np.clip(1.0 - v * 0.75, 0.18, 1.0) * np.sin(14.0 * t + 4.2 * v)
        train = 0.065 * np.power(np.clip(1.0 - v / 0.42, 0.0, 1.0), 1.8) * np.clip(-np.sin(t), 0.0, 1.0)
        ao = 0.78 + 0.22 * np.clip(0.5 + 0.5 * np.sin(14.0 * t + 4.2 * v), 0.0, 1.0)
        return rx, rz + train, pleats, np.zeros_like(v), ao

    def color(v, t, dr):
        c0 = np.array([0.74, 0.62, 0.46], dtype=np.float32)
        c1 = np.array([0.93, 0.86, 0.75], dtype=np.float32)
        mix = np.clip(v * 0.88 + 0.12 * np.sin(t), 0.0, 1.0)[..., None]
        rgb = c0 * (1.0 - mix) + c1 * mix
        sash = np.exp(-((v - 0.65) ** 2) / 0.0005)[..., None]
        rgb = rgb * (1.0 - 0.85 * sash) + np.array([0.86, 0.70, 0.38], dtype=np.float32) * (0.85 * sash)
        return np.clip(rgb + np.clip(dr * 3.0, -0.04, 0.06)[..., None], 0.0, 1.0)

    def shawl_prof(v, t):
        rx = 0.20 + 0.055 * (1.0 - v)
        rz = 0.14 + 0.042 * (1.0 - v)
        dr = 0.014 * np.sin(10.0 * t + 5.0 * v)
        return rx, rz, dr, np.zeros_like(v), 0.90 + 0.10 * v

    def shawl_col(v, t, dr):
        rgb = np.broadcast_to(np.array([0.96, 0.91, 0.82], dtype=np.float32), (*v.shape, 3)).copy()
        emb = np.exp(-((v - 0.09) ** 2) / 0.0018) * (0.55 + 0.45 * np.sin(24.0 * t))
        rgb[..., 0] -= 0.08 * emb
        rgb[..., 1] -= 0.15 * emb
        rgb[..., 2] -= 0.32 * emb
        return np.clip(rgb, 0.0, 1.0)

    gown = make_body(136, 132, -0.82, 0.42, profile, color, alpha=0.99, sheen=0.38, sheen_color=(1.0, 0.95, 0.84), rng=rng)
    shawl = make_body(34, 96, 0.14, 0.38, shawl_prof, shawl_col, alpha=0.42, sheen=0.42, sheen_color=(1.0, 0.96, 0.88), rim_strength=0.45, rng=rng)
    return merge_parts([gown, shawl, make_smooth_bust_head(rng, 0.0), make_pedestal_disc(-0.84, 0.46)])


def build_look_emerald(rng: np.random.Generator) -> dict[str, np.ndarray]:
    def profile(v, t):
        skirt = 0.36 * np.power(np.clip(1.0 - v / 0.62, 0.0, 1.0), 1.18)
        waist = -0.068 * np.exp(-((v - 0.64) ** 2) / 0.009)
        bust = 0.058 * np.exp(-((v - 0.81) ** 2) / 0.010) * (0.55 + 0.55 * np.clip(np.sin(t), 0.0, 1.0))
        shoulder = 0.055 * np.exp(-((v - 0.94) ** 2) / 0.007)
        rx = 0.145 + skirt + waist + shoulder
        rz = 0.105 + skirt * 0.85 + waist * 0.62 + bust + shoulder * 0.25
        pleats = 0.025 * np.power(np.clip(1.0 - v / 0.65, 0.0, 1.0), 0.85) * np.sin(16.0 * t)
        ao = 0.72 + 0.28 * np.clip(0.5 + 0.5 * np.sin(16.0 * t), 0.0, 1.0)
        return rx, rz, pleats, np.zeros_like(v), ao

    def color(v, t, dr):
        c0 = np.array([0.05, 0.24, 0.18], dtype=np.float32)
        c1 = np.array([0.10, 0.44, 0.32], dtype=np.float32)
        mix = np.clip(v * 0.72 + 0.28 * np.clip(dr * 18.0 + 0.5, 0.0, 1.0), 0.0, 1.0)[..., None]
        rgb = c0 * (1.0 - mix) + c1 * mix
        gold_m = (
            np.exp(-((v - 0.64) ** 2) / 0.0005)
            + np.exp(-((v - 0.08) ** 2) / 0.0009) * (0.5 + 0.5 * np.cos(22.0 * t))
            + np.exp(-((v - 0.84) ** 2) / 0.0006) * (0.45 + 0.55 * np.cos(18.0 * t))
        )
        gold_m = np.clip(gold_m, 0.0, 1.0)[..., None]
        rgb = rgb * (1.0 - 0.88 * gold_m) + np.array([0.85, 0.69, 0.30], dtype=np.float32) * (0.88 * gold_m)
        lace = np.clip((v - 0.945) / 0.045, 0.0, 1.0)[..., None]
        return np.clip(rgb * (1.0 - lace) + np.array([0.93, 0.90, 0.84], dtype=np.float32) * lace, 0.0, 1.0)

    gown = make_body(138, 136, -0.82, 0.42, profile, color, alpha=0.99, sheen=0.45, sheen_color=(0.68, 0.96, 0.82), rim_strength=0.38, rng=rng)
    return merge_parts([
        gown,
        make_sleeve(-1.0, (0.08, 0.38, 0.27), radius=0.072, y0=0.25, y1=0.42, x_off=0.20, rng=rng),
        make_sleeve(1.0, (0.08, 0.38, 0.27), radius=0.072, y0=0.25, y1=0.42, x_off=0.20, rng=rng),
        make_smooth_bust_head(rng, 0.0),
        make_pedestal_disc(-0.84, 0.50),
    ])


def build_look_celadon_qipao(rng: np.random.Generator) -> dict[str, np.ndarray]:
    def profile(v, t):
        bubble = 0.135 * np.exp(-((v - 0.26) ** 2) / 0.025)
        waist = -0.056 * np.exp(-((v - 0.62) ** 2) / 0.011)
        hip = 0.050 * np.exp(-((v - 0.45) ** 2) / 0.014)
        bust = 0.054 * np.exp(-((v - 0.79) ** 2) / 0.010) * (0.55 + 0.55 * np.clip(np.sin(t), 0.0, 1.0))
        collar = -0.088 * np.clip((v - 0.89) / 0.11, 0.0, 1.0)
        rx = 0.140 + bubble + waist + hip + collar
        rz = 0.102 + bubble * 0.82 + waist * 0.60 + hip * 0.82 + bust + collar * 0.65
        dr = 0.014 * (bubble / 0.135) * np.sin(18.0 * t)
        ao = 0.84 + 0.16 * np.clip(0.5 + 0.5 * np.sin(18.0 * t), 0.0, 1.0)
        return rx, rz, dr, np.zeros_like(v), ao

    def color(v, t, dr):
        c0 = np.array([0.56, 0.72, 0.67], dtype=np.float32)
        c1 = np.array([0.84, 0.91, 0.88], dtype=np.float32)
        mix = np.clip(v, 0.0, 1.0)[..., None]
        rgb = c0 * (1.0 - mix) + c1 * mix
        placket_t = np.pi * 0.5 - 0.52 * np.clip((0.92 - v) / 0.25, 0.0, 1.0)
        placket = np.exp(-((t - placket_t) ** 2) / 0.0028) * ((v > 0.66) & (v < 0.95))
        collar_trim = np.exp(-((v - 0.985) ** 2) / 0.0005)
        trim = np.clip(placket + collar_trim, 0.0, 1.0)[..., None]
        rgb = rgb * (1.0 - 0.82 * trim) + np.array([0.78, 0.68, 0.44], dtype=np.float32) * (0.82 * trim)
        motif = np.exp(-((v - 0.28) ** 2) / 0.018) * np.clip(np.sin(6.0 * t + 9.0 * v) * np.cos(4.0 * t - 5.0 * v), 0.0, 1.0)
        rgb -= motif[..., None] * np.array([0.13, 0.10, 0.08], dtype=np.float32)
        return np.clip(rgb, 0.0, 1.0)

    def leg(side: float) -> dict[str, np.ndarray]:
        ny, nt = 32, 34
        v = np.linspace(0.0, 1.0, ny)
        t = np.linspace(0.0, 2.0 * np.pi, nt, endpoint=False)
        vv, tt = np.meshgrid(v, t, indexing="ij")
        r = 0.036 + 0.018 * vv
        pts = np.stack([side * 0.062 + r * np.cos(tt), -0.82 + vv * 0.38, r * np.sin(tt)], axis=-1)
        rgb = np.broadcast_to(np.array([0.87, 0.80, 0.74], dtype=np.float32), pts.shape).copy()
        return pack_grid_splats(pts, rgb, tangent_scale=1.55, alpha=0.98, sheen=0.14, rng=rng, jitter=0.001)

    qipao = make_body(128, 128, -0.48, 0.44, profile, color, alpha=0.99, sheen=0.35, sheen_color=(0.94, 1.0, 0.96), rim_strength=0.34, rng=rng)
    return merge_parts([qipao, leg(-1.0), leg(1.0), make_smooth_bust_head(rng, 0.01), make_pedestal_disc(-0.84, 0.40)])


def build_look_obsidian_coat(rng: np.random.Generator) -> dict[str, np.ndarray]:
    def profile(v, t):
        flare = 0.25 * np.power(np.clip(1.0 - v / 0.56, 0.0, 1.0), 1.32)
        waist = -0.068 * np.exp(-((v - 0.61) ** 2) / 0.009)
        shoulder = 0.088 * np.exp(-((v - 0.93) ** 2) / 0.006) * (0.85 + 0.15 * np.abs(np.cos(t)))
        rx = 0.155 + flare + waist + shoulder
        rz = 0.108 + flare * 0.76 + waist * 0.62 + shoulder * 0.22
        pleats = 0.015 * np.clip(1.0 - v / 0.56, 0.0, 1.0) * np.sin(10.0 * t)
        ao = 0.76 + 0.24 * np.clip(0.5 + 0.5 * np.cos(10.0 * t), 0.0, 1.0)
        return rx, rz, pleats, np.zeros_like(v), ao

    def color(v, t, dr):
        c0 = np.array([0.15, 0.15, 0.17], dtype=np.float32)
        c1 = np.array([0.28, 0.27, 0.30], dtype=np.float32)
        rgb = c0 + (c1 - c0) * np.clip(v, 0.0, 1.0)[..., None]
        seam = np.exp(-((t - np.pi * 0.5) ** 2) / 0.0014) * (v < 0.88)
        belt = np.exp(-((v - 0.61) ** 2) / 0.0008)
        lapel_l = np.exp(-((t - (np.pi * 0.5 + 0.20 * (v - 0.66))) ** 2) / 0.0018) * ((v >= 0.65) & (v <= 0.96))
        lapel_r = np.exp(-((t - (np.pi * 0.5 - 0.20 * (v - 0.66))) ** 2) / 0.0018) * ((v >= 0.65) & (v <= 0.96))
        pipe = np.clip(seam + belt + lapel_l + lapel_r, 0.0, 1.0)[..., None]
        return np.clip(rgb * (1.0 - 0.85 * pipe) + np.array([0.86, 0.76, 0.58], dtype=np.float32) * (0.85 * pipe), 0.0, 1.0)

    coat = make_body(132, 132, -0.82, 0.42, profile, color, alpha=0.99, sheen=0.42, sheen_color=(0.88, 0.86, 0.92), rim_strength=0.48, rng=rng)
    return merge_parts([coat, make_smooth_bust_head(rng, 0.0), make_pedestal_disc(-0.84, 0.44)])


def write_ply(path: Path, data: dict[str, np.ndarray]) -> None:
    pos = data["pos"].astype(np.float32)
    normals = data["normals"].astype(np.float32)
    rgb = np.clip(data["rgb"].astype(np.float32), 0.0, 1.0)
    f_dc = (rgb - 0.5) / SH_C0
    alpha = np.clip(data["opacity"].astype(np.float32), 1e-4, 1.0 - 1e-4)
    opacity = np.log(alpha / (1.0 - alpha))
    scale = np.log(np.maximum(data["scales"].astype(np.float32), 1e-5))
    rot = data["rot"].astype(np.float32)

    dtype = np.dtype([
        ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
        ("nx", "<f4"), ("ny", "<f4"), ("nz", "<f4"),
        ("f_dc_0", "<f4"), ("f_dc_1", "<f4"), ("f_dc_2", "<f4"),
        ("opacity", "<f4"),
        ("scale_0", "<f4"), ("scale_1", "<f4"), ("scale_2", "<f4"),
        ("rot_0", "<f4"), ("rot_1", "<f4"), ("rot_2", "<f4"), ("rot_3", "<f4"),
    ])
    arr = np.empty(len(pos), dtype=dtype)
    arr["x"], arr["y"], arr["z"] = pos[:, 0], pos[:, 1], pos[:, 2]
    arr["nx"], arr["ny"], arr["nz"] = normals[:, 0], normals[:, 1], normals[:, 2]
    arr["f_dc_0"], arr["f_dc_1"], arr["f_dc_2"] = f_dc[:, 0], f_dc[:, 1], f_dc[:, 2]
    arr["opacity"] = opacity[:, 0]
    arr["scale_0"], arr["scale_1"], arr["scale_2"] = scale[:, 0], scale[:, 1], scale[:, 2]
    arr["rot_0"], arr["rot_1"], arr["rot_2"], arr["rot_3"] = rot[:, 0], rot[:, 1], rot[:, 2], rot[:, 3]

    header = (
        "ply\n"
        "format binary_little_endian 1.0\n"
        f"element vertex {len(pos)}\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property float nx\nproperty float ny\nproperty float nz\n"
        "property float f_dc_0\nproperty float f_dc_1\nproperty float f_dc_2\n"
        "property float opacity\n"
        "property float scale_0\nproperty float scale_1\nproperty float scale_2\n"
        "property float rot_0\nproperty float rot_1\nproperty float rot_2\nproperty float rot_3\n"
        "end_header\n"
    ).encode("ascii")

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(header)
        f.write(arr.tobytes())


def render_poster(data: dict[str, np.ndarray], out_path: Path, yaw_deg: float, pitch_deg: float, dist: float, w=600, h=860) -> None:
    """Soft silky Gaussian splat painter renderer matching each look's default camera view."""
    pos = data["pos"]
    rgb = data["rgb"]
    alpha = data["opacity"][:, 0]

    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - w * 0.5) / (w * 0.62)
    ny = (yy - h * 0.46) / (h * 0.62)
    vig = np.clip(1.0 - 0.62 * (nx * nx + ny * ny), 0.25, 1.0)
    canvas = np.zeros((h, w, 3), dtype=np.float32)
    canvas[..., 0] = (11.0 + 20.0 * vig) / 255.0
    canvas[..., 1] = (11.0 + 19.0 * vig) / 255.0
    canvas[..., 2] = (13.0 + 21.0 * vig) / 255.0

    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    fov_rad = math.radians(28.0)
    fy = (h * 0.5) / math.tan(fov_rad * 0.5)
    fx = fy

    cam_pos = np.array([
        dist * math.cos(pitch) * math.sin(yaw),
        dist * math.sin(pitch) + 0.0,
        dist * math.cos(pitch) * math.cos(yaw),
    ], dtype=np.float32)
    forward = normalize((np.array([0.0, 0.0, 0.0], dtype=np.float32) - cam_pos)[None, :])[0]
    right = normalize(np.cross(forward, np.array([0.0, 1.0, 0.0], dtype=np.float32))[None, :])[0]
    up = np.cross(right, forward)

    rel = pos - cam_pos[None, :]
    xc, yc, zc = rel @ right, rel @ up, rel @ forward
    valid = zc > 0.4
    xc, yc, zc, rgb_v, a_v = xc[valid], yc[valid], zc[valid], rgb[valid], alpha[valid]
    order = np.argsort(-zc)
    xc, yc, zc, rgb_v, a_v = xc[order], yc[order], zc[order], rgb_v[order], a_v[order]

    px = np.round(w * 0.5 + (xc / zc) * fx).astype(np.int32)
    py = np.round(h * 0.5 - (yc / zc) * fy).astype(np.int32)
    r_max = 6
    in_b = (px >= r_max) & (px < w - r_max) & (py >= r_max) & (py < h - r_max)
    px, py, rgb_v, a_v = px[in_b], py[in_b], rgb_v[in_b], a_v[in_b]

    # Larger soft circular Gaussian disk stamp so neighboring splats fuse into silky cloth
    offsets = []
    sigma = 2.4
    for dy in range(-5, 6):
        for dx in range(-5, 6):
            r2 = dx * dx + dy * dy
            if r2 <= 22:
                wt = math.exp(-r2 / (2.0 * sigma * sigma))
                if wt > 0.14:
                    offsets.append((dx, dy, wt))

    for dx, dy, kw in offsets:
        xi = px + dx
        yi = py + dy
        aw = (a_v * kw * 0.96)[:, None]
        canvas[yi, xi] = canvas[yi, xi] * (1.0 - aw) + rgb_v * aw

    img = Image.fromarray(np.clip(canvas * 255.0, 0, 255).astype(np.uint8))
    img = img.filter(ImageFilter.GaussianBlur(radius=0.55))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="JPEG", quality=92)


def main() -> None:
    rng = np.random.default_rng(7)
    looks_spec = [
        {
            "id": "champagne-silk",
            "number": "01",
            "title": "香槟轻纱",
            "titleEn": "Champagne Silk & Organza",
            "subtitle": "香槟真丝斜裁晚礼服 · 半透轻纱披肩",
            "collection": "Evening",
            "collectionZh": "晚礼服",
            "mode": "full-3d",
            "builder": build_look_champagne,
            "pitchLimits": [-36, 76],
            "defaultView": {"yaw": 14, "pitch": 5, "distance": 4.25, "target": [0, 0.0, 0], "fov": 28},
            "presets": [
                {"id": "full", "label": "Full Look", "labelZh": "全景", "yaw": 14, "pitch": 5, "distance": 4.25, "target": [0, 0.0, 0]},
                {"id": "portrait", "label": "Portrait", "labelZh": "近颜", "yaw": -10, "pitch": 5, "distance": 1.65, "target": [0, 0.56, 0.0]},
                {"id": "back", "label": "Back", "labelZh": "背面", "yaw": 176, "pitch": 7, "distance": 4.15, "target": [0, 0.0, 0]},
            ],
        },
        {
            "id": "emerald-velvet",
            "number": "02",
            "title": "墨绿丝绒",
            "titleEn": "Emerald Velvet Couture",
            "subtitle": "墨绿丝绒束腰蓬裙 · 鎏金刺绣与象牙蕾丝领",
            "collection": "Couture",
            "collectionZh": "高定礼服",
            "mode": "full-3d",
            "builder": build_look_emerald,
            "pitchLimits": [-36, 76],
            "defaultView": {"yaw": -12, "pitch": 5, "distance": 4.35, "target": [0, 0.0, 0], "fov": 28},
            "presets": [
                {"id": "full", "label": "Full Look", "labelZh": "全景", "yaw": -12, "pitch": 5, "distance": 4.35, "target": [0, 0.0, 0]},
                {"id": "portrait", "label": "Portrait", "labelZh": "近颜", "yaw": 10, "pitch": 6, "distance": 1.65, "target": [0, 0.55, 0.0]},
                {"id": "back", "label": "Back", "labelZh": "背面", "yaw": 182, "pitch": 7, "distance": 4.30, "target": [0, 0.0, 0]},
            ],
        },
        {
            "id": "celadon-qipao",
            "number": "03",
            "title": "浅青花苞旗袍",
            "titleEn": "Celadon Bubble-Hem Qipao",
            "subtitle": "新中式花苞裙摆 · 立领盘扣金边与水墨暗纹",
            "collection": "New Chinese",
            "collectionZh": "新中式旗袍",
            "mode": "orbit-360",
            "builder": build_look_celadon_qipao,
            "pitchLimits": [-14, 24],
            "defaultView": {"yaw": 18, "pitch": 4, "distance": 4.15, "target": [0, 0.0, 0], "fov": 28},
            "presets": [
                {"id": "full", "label": "Full Look", "labelZh": "全景", "yaw": 18, "pitch": 4, "distance": 4.15, "target": [0, 0.0, 0]},
                {"id": "portrait", "label": "Portrait", "labelZh": "近颜", "yaw": 0, "pitch": 5, "distance": 1.60, "target": [0, 0.56, 0.0]},
                {"id": "back", "label": "Back", "labelZh": "背面", "yaw": 180, "pitch": 5, "distance": 4.15, "target": [0, 0.0, 0]},
            ],
        },
        {
            "id": "obsidian-coat",
            "number": "04",
            "title": "曜黑雕塑大衣",
            "titleEn": "Obsidian Architectural Coat",
            "subtitle": "雕塑廓形双排扣大衣裙 · 香槟金滚边与束腰",
            "collection": "Couture",
            "collectionZh": "高定礼服",
            "mode": "full-3d",
            "builder": build_look_obsidian_coat,
            "pitchLimits": [-36, 76],
            "defaultView": {"yaw": -16, "pitch": 5, "distance": 4.25, "target": [0, 0.0, 0], "fov": 28},
            "presets": [
                {"id": "full", "label": "Full Look", "labelZh": "全景", "yaw": -16, "pitch": 5, "distance": 4.25, "target": [0, 0.0, 0]},
                {"id": "portrait", "label": "Portrait", "labelZh": "近颜", "yaw": 14, "pitch": 6, "distance": 1.65, "target": [0, 0.55, 0.0]},
                {"id": "back", "label": "Back", "labelZh": "背面", "yaw": 178, "pitch": 7, "distance": 4.20, "target": [0, 0.0, 0]},
            ],
        },
    ]

    catalog_looks = []
    for spec in looks_spec:
        data = spec["builder"](rng)
        model_path = MODELS_DIR / f"{spec['id']}.ply"
        poster_path = POSTERS_DIR / f"{spec['id']}.jpg"
        write_ply(model_path, data)
        dv = spec["defaultView"]
        render_poster(data, poster_path, dv["yaw"], dv["pitch"], dv["distance"])
        size_mb = os.path.getsize(model_path) / (1024 * 1024)
        print(f"Generated {model_path.name}: {len(data['pos'])} splats ({size_mb:.2f} MB) + poster")

        catalog_looks.append({
            "id": spec["id"],
            "number": spec["number"],
            "title": spec["title"],
            "titleEn": spec["titleEn"],
            "subtitle": spec["subtitle"],
            "collection": spec["collection"],
            "collectionZh": spec["collectionZh"],
            "mode": spec["mode"],
            "modelUrl": f"./models/{spec['id']}.ply",
            "posterUrl": f"./posters/{spec['id']}.jpg",
            "orientation": "y-up",
            "pitchLimits": spec["pitchLimits"],
            "defaultView": spec["defaultView"],
            "presets": spec["presets"],
            "sourceNote": "内置演示雕塑 3DGS（可在右上角「+ 生成/导入」替换为你的 .spz/.sog/.ply）",
            "sourceLabel": "原创程序化演示（scripts/generate_demo_splats.py）",
            "licenseNote": "Original procedural demo asset (no third-party model data)",
        })

    catalog = {
        "brand": "ATELIER 3DGS",
        "subtitle": "Interactive 3D Gaussian Splatting Showroom",
        "season": "DIGITAL ARCHIVE — STUDIO EDITION",
        "creatorLabel": "",
        "creatorUrl": "",
        "looks": catalog_looks,
    }
    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)
    print(f"Wrote catalog: {CATALOG_PATH} ({len(catalog_looks)} looks)")


if __name__ == "__main__":
    main()
