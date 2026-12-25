#!/usr/bin/env python3
"""
Local / Remote Character-Photo → 3D Gaussian Splat Generation Server (zero extra deps).

Supports three pluggable backends:
  - sharp       : Apple ml-sharp (single image → metric 3DGS .ply in <1s; non-commercial research license)
  - trellis     : Microsoft TRELLIS (single image → 360° 3DGS .ply; MIT license; NVIDIA GPU >=16-24GB recommended)
  - multiview   : Multi-view image/video folder → COLMAP + gsplat/Brush → .ply (photorealistic 360° couture)

Automatically compresses .ply → .spz when `@playcanvas/splat-transform` is installed on PATH.

Run:
  python3 server/generate_server.py --port 8788
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
JOBS_DIR = ROOT / "server" / "work"
GENERATED_DIR = ROOT / "server" / "generated"
JOBS_DIR.mkdir(parents=True, exist_ok=True)
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def detect_hardware_and_engines() -> dict[str, Any]:
    device = "cpu"
    vram_gb: float | None = None
    notes: list[str] = []

    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            device = f"cuda ({torch.cuda.get_device_name(0)})"
            props = torch.cuda.get_device_properties(0)
            vram_gb = round(props.total_memory / (1024**3), 1)
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            device = "mps (Apple Silicon)"
            notes.append("检测到 Apple Silicon MPS：可运行轻量单图转 3DGS（如 ml-sharp），但完整 360° 服装重建/TRELLIS 建议使用 NVIDIA >=16-24GB 云端 GPU 或 Colab。")
    except Exception:
        notes.append("当前 Python 环境未安装 PyTorch，仅支持查看/导入模式与健康检查。")

    has_sharp = shutil.which("sharp") is not None or _module_exists("sharp")
    has_trellis = _module_exists("trellis") or bool(os.environ.get("TRELLIS_REPO_DIR"))
    has_colmap = shutil.which("colmap") is not None
    has_ffmpeg = shutil.which("ffmpeg") is not None
    has_splat_transform = shutil.which("splat-transform") is not None

    if not has_sharp:
        notes.append("未安装 apple/ml-sharp CLI：可执行 `pip install git+https://github.com/apple/ml-sharp.git`（注意：非商用研究许可）。")
    if not has_trellis:
        notes.append("未配置 Microsoft TRELLIS：需设置 TRELLIS_REPO_DIR 并在 NVIDIA GPU (>=16GB VRAM) 上运行（MIT 可商用）。")
    if not has_splat_transform:
        notes.append("未安装 @playcanvas/splat-transform：将直接输出 .ply（安装 `npm i -g @playcanvas/splat-transform` 可自动压成 .spz，体积约缩 10 倍）。")

    return {
        "ok": True,
        "device": device,
        "platform": f"{platform.system()} {platform.machine()}",
        "vramGb": vram_gb,
        "engines": {
            "sharp": has_sharp,
            "trellis": has_trellis,
            "multiviewGs": has_colmap and has_ffmpeg,
            "splatTransform": has_splat_transform,
            "ffmpeg": has_ffmpeg,
            "colmap": has_colmap,
        },
        "notes": notes,
    }


def _module_exists(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def _update_job(job_id: str, **fields: Any) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        job.update(fields)


def _compress_to_spz(ply_path: Path, out_spz: Path) -> bool:
    if not shutil.which("splat-transform"):
        return False
    proc = subprocess.run(
        ["splat-transform", str(ply_path), str(out_spz)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    return proc.returncode == 0 and out_spz.exists() and out_spz.stat().st_size > 0


def _run_sharp(input_img: Path, out_dir: Path, job_id: str) -> Path:
    _update_job(job_id, stage="正在调用 Apple ml-sharp 预测 3D 高斯...", progress=30)
    cmd = ["sharp", "predict", "-i", str(input_img), "-o", str(out_dir)]
    if not shutil.which("sharp"):
        cmd = [sys.executable, "-m", "sharp", "predict", "-i", str(input_img), "-o", str(out_dir)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"ml-sharp 运行失败:\n{(proc.stderr or proc.stdout)[-800:]}")
    plys = sorted(out_dir.rglob("*.ply"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not plys:
        raise RuntimeError("ml-sharp 未产出 .ply 文件")
    return plys[0]


def _run_trellis(input_img: Path, out_dir: Path, job_id: str) -> Path:
    repo_dir = os.environ.get("TRELLIS_REPO_DIR", "").strip()
    if not repo_dir or not Path(repo_dir).exists():
        raise RuntimeError("未设置有效的 TRELLIS_REPO_DIR 环境变量。请参考 server/colab_generate_splat.py 在 NVIDIA GPU 环境运行。")
    _update_job(job_id, stage="正在调用 Microsoft TRELLIS 生成 360° 3D 高斯...", progress=28)
    out_ply = out_dir / "trellis_output.ply"
    runner_code = (
        "import os, sys\n"
        f"sys.path.insert(0, {repo_dir!r})\n"
        "from PIL import Image\n"
        "from trellis.pipelines import TrellisImageTo3DPipeline\n"
        "pipe = TrellisImageTo3DPipeline.from_pretrained('microsoft/TRELLIS-image-large')\n"
        "pipe.cuda()\n"
        f"img = Image.open({str(input_img)!r}).convert('RGBA')\n"
        "outputs = pipe.run(img, seed=42)\n"
        f"outputs['gaussian'][0].save_ply({str(out_ply)!r})\n"
    )
    proc = subprocess.run([sys.executable, "-c", runner_code], capture_output=True, text=True, timeout=900)
    if proc.returncode != 0 or not out_ply.exists():
        raise RuntimeError(f"TRELLIS 运行失败:\n{(proc.stderr or proc.stdout)[-900:]}")
    return out_ply


def _execute_generation(job_id: str, input_img: Path, poster_out: Path, engine: str) -> None:
    try:
        out_dir = JOBS_DIR / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        _update_job(job_id, status="running", progress=12, stage="正在预处理输入人物图片...")

        shutil.copy2(input_img, poster_out)

        if engine == "sharp":
            ply_path = _run_sharp(input_img, out_dir, job_id)
        elif engine == "trellis":
            ply_path = _run_trellis(input_img, out_dir, job_id)
        else:
            raise RuntimeError(
                "多视图超写实管线（multi-view → COLMAP → 3DGS）请上传 36–66 视角图集或环拍视频到 Colab 运行 server/colab_generate_splat.py。"
            )

        _update_job(job_id, stage="正在后处理与压缩模型...", progress=78)
        final_spz = GENERATED_DIR / f"{job_id}.spz"
        final_ply = GENERATED_DIR / f"{job_id}.ply"

        if _compress_to_spz(ply_path, final_spz):
            _update_job(
                job_id,
                status="done",
                progress=100,
                stage="已生成并压缩为 .spz",
                modelUrl=f"/generated/{final_spz.name}",
                posterUrl=f"/generated/{poster_out.name}",
                format="spz",
            )
        else:
            shutil.copy2(ply_path, final_ply)
            _update_job(
                job_id,
                status="done",
                progress=100,
                stage="已生成 .ply（未安装 splat-transform，跳过 SPZ 压缩）",
                modelUrl=f"/generated/{final_ply.name}",
                posterUrl=f"/generated/{poster_out.name}",
                format="ply",
            )
    except Exception as exc:
        _update_job(job_id, status="failed", progress=100, stage="生成失败", error=str(exc))


class ShowroomAPIHandler(BaseHTTPRequestHandler):
    def _set_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._set_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._set_cors()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json(200, detect_hardware_and_engines())
            return

        if parsed.path.startswith("/api/jobs/"):
            job_id = parsed.path.split("/api/jobs/", 1)[1].strip()
            with _JOBS_LOCK:
                job = _JOBS.get(job_id)
            if not job:
                self._send_json(404, {"error": "job not found"})
                return
            self._send_json(200, job)
            return

        if parsed.path.startswith("/generated/"):
            rel = parsed.path.split("/generated/", 1)[1].strip()
            target = (GENERATED_DIR / rel).resolve()
            if GENERATED_DIR.resolve() not in target.parents or not target.is_file():
                self._send_json(404, {"error": "file not found"})
                return
            mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            data = target.read_bytes()
            self.send_response(200)
            self._set_cors()
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/generate":
            self._send_json(404, {"error": "not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 25 * 1024 * 1024:
                self._send_json(400, {"error": "请求体大小无效（限制 25MB）"})
                return
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as exc:
            self._send_json(400, {"error": f"JSON 解析失败: {exc}"})
            return

        engine = str(body.get("engine") or "sharp").strip().lower()
        img_b64 = str(body.get("imageBase64") or "").strip()
        filename = str(body.get("filename") or "input.png").strip()
        if not img_b64:
            self._send_json(400, {"error": "缺少 imageBase64 图片数据"})
            return

        if "," in img_b64 and img_b64.startswith("data:"):
            img_b64 = img_b64.split(",", 1)[1]

        try:
            img_bytes = base64.b64decode(img_b64)
        except Exception:
            self._send_json(400, {"error": "Base64 图片解码失败"})
            return

        ext = Path(filename).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            ext = ".png"

        job_id = f"gen_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        job_dir = JOBS_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        input_path = job_dir / f"input{ext}"
        poster_path = GENERATED_DIR / f"{job_id}_poster{ext}"
        input_path.write_bytes(img_bytes)

        health = detect_hardware_and_engines()
        if engine == "sharp" and not health["engines"]["sharp"]:
            self._send_json(
                501,
                {
                    "error": "本地未安装 Apple ml-sharp。请按 README 安装，或直接切换「导入已有模型」拖入 .spz/.ply，或在 Colab 运行 server/colab_generate_splat.py。",
                    "health": health,
                },
            )
            return
        if engine == "trellis" and not health["engines"]["trellis"]:
            self._send_json(
                501,
                {
                    "error": "本地未配置 Microsoft TRELLIS（需 NVIDIA GPU >=16GB VRAM + TRELLIS_REPO_DIR）。建议使用 Colab L4/A100 运行 server/colab_generate_splat.py。",
                    "health": health,
                },
            )
            return

        job_record = {
            "jobId": job_id,
            "status": "queued",
            "progress": 5,
            "stage": "任务已创建，准备启动引擎...",
            "log": "",
            "engine": engine,
        }
        with _JOBS_LOCK:
            _JOBS[job_id] = job_record

        threading.Thread(target=_execute_generation, args=(job_id, input_path, poster_path, engine), daemon=True).start()
        self._send_json(202, job_record)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[generate_server] {format % args}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="ATELIER 3DGS local photo-to-splat API server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()

    info = detect_hardware_and_engines()
    print(f"ATELIER 3DGS Generator Server running at http://{args.host}:{args.port}")
    print(f"Detected device: {info['device']} | engines: {info['engines']}")
    server = ThreadingHTTPServer((args.host, args.port), ShowroomAPIHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
