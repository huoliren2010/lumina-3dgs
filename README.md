# LUMINA 3DGS — Interactive 3D Fashion Showroom

100% 原创洁净室（clean-room）实现的交互式 **3D Gaussian Splatting（3DGS）时尚展厅**，基于 **React 19 + Vite + TypeScript + PlayCanvas GSplat**，支持 `.spz`（含 v3 Gzip 与 v4 ZSTD）/ `.sog` / `.ply` / `.splat` 全格式实时渲染、预设机位、双背景主题、操控设置、画廊筛选、PWA 以及**单图 / 环绕视频转 3DGS** 云端管线。

- **在线预览（GitHub Pages）**：[`https://huoliren2010.github.io/lumina-3dgs/`](https://huoliren2010.github.io/lumina-3dgs/)

## 快速启动（仅查看与本地导入，零显卡依赖）

```bash
npm install
npm run dev
```

打开浏览器访问终端输出的地址（默认 `http://localhost:5178`）。

- 支持直接将任意 `.spz` / `.sog` / `.ply` / `.splat` 文件**拖进网页舞台**或通过右上角「**+ 生成 / 导入**」即时预览，并一键导出更新后的 `catalog.json`。
- 如需重新生成纯程序化演示雕塑模型，运行 `npm run gen:demo`。

## 已实现的全部展厅功能

- **PlayCanvas GSplat 引擎 + SPZ v4 纯 JS 解码**：原生解析 `.ply` / `.sog` + 官方 `SpzParser` 解析 Niantic `.spz`（内置 `fzstd` 透明解码 SPZ v4 ZSTD，开箱即用无需额外配置 WASM）+ 内置 `.splat` 内存转换 + `fitSize` 自动尺度归一化。
- **双展示模式**：`full-3d`（全视角自由仰俯与 360°）与 `orbit-360`（水平环拍，自动锁定最佳仰俯角范围）。
- **平滑加载体验**：启动闪屏、顶部细进度条、流式下载百分比与解码状态、封面图（Poster）渐隐过渡、报错重试按钮。
- **机位与操控**：全景 / 近颜 / 侧面 / 背面预设平滑过渡、优雅微转（自动旋转，拖拽时自动暂停、`Space` 切换）、黑曜石棚拍 / 暖灰白画廊双主题、左右切换（键盘 `←` / `→`）、双击 / `R` 复位、`?look=<id>` 深链同步。
- **操控设置面板（`localStorage` 持久化）**：滚轮模式（缩放 / 移轴）、左键与双指模式（左键旋转 / 左键平移）、缩放速度滑块（`0.4×–2.5×`）、贴脸查看（解除最小安全距）、机位 JSON 复制按钮（本地/内网默认可见，公网需手动或 `?debug=1` 开启）。
- **全系列画廊、胶片条与逐条出处展示**：底部缩略图胶片条、全屏系列筛选画廊 Overlay、每套造型自动展示参考出处、生成引擎与许可说明。
- **PWA 支持**：内置 `manifest.webmanifest`、iOS 安全区适配。

## 云端 3DGS 资产生成管线（零本地 Mac 算力）

| 路线 | 效果定位 | 推荐硬件 | 许可 |
| --- | --- | --- | --- |
| **环绕视频 + `pycolmap` + `gsplat` v6**（[`server/kaggle_gsplat_360.py`](./server/kaggle_gsplat_360.py)） | **真 360° 全身 3DGS**（含完整背面与发饰细节，约 `1.3 MB` `.spz`），内置有界 Sigmoid RGB、11×11 高斯窗 SSIM、72 视角视觉外壳裁剪与自动正面朝向对齐 | 免费 **Kaggle T4 (16GB)**（约 16–20 分钟/个）或任意 NVIDIA GPU | Apache-2.0 (`gsplat`) / BSD-3 (`pycolmap`) |
| **Apple `ml-sharp`** | 单张全身照 `<1 秒` 转空间 3DGS `.spz`（约 `3–4 MB`），适合正面 / 小幅环拍 | Kaggle T4 / Apple Silicon MPS / 任意 NVIDIA GPU | **非商用研究许可**（见 `APPLE_ML_SHARP_LICENSE_MODEL.txt`） |
| **Microsoft `TRELLIS`**（[`server/colab_generate_splat.py`](./server/colab_generate_splat.py)） | 单张正面图 30 秒直出真 360° 3DGS `.spz` | NVIDIA GPU ≥16–24GB 显存（L4 / A100 / RTX 4090） | **MIT** |

可选本地转发后端（供「+ 生成 / 导入」调用）：

```bash
npm run server   # 默认监听 http://127.0.0.1:8788
```

## 生产构建

```bash
npm run build
npm run preview
```

## 素材来源与合规声明（非商用研究用途）

完整资产出处、参考帖链接、开源库列表与合规边界请见 [`CREDITS.md`](./CREDITS.md)。

> **Apple Machine Learning Research Model is licensed under the Apple Machine Learning Research Model License Agreement.**
> 本仓库内置的 `sc-*.spz` 模型基于 Apple `ml-sharp` 生成，仅限**非商用研究与个人技术演示**（完整协议见 [`APPLE_ML_SHARP_LICENSE_MODEL.txt`](./APPLE_ML_SHARP_LICENSE_MODEL.txt)）。本仓库**不包含**任何来自 `splat-model.deepmint.studio`（`@aipixz`）的原站 `.spz` 模型、海报图或源码。
