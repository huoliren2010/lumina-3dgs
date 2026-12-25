# 素材来源、开源依赖与合规声明 (Credits & Compliance)

本文档列明本项目代码、内置演示素材、公开研究展示模型、本地可选私有镜像与 3DGS 生成管线的全部原始来源、仓库地址与许可协议，以规避版权与商用合规风险。

> **重要合规说明**：本仓库（`huoliren2010/lumina-3dgs`）及 GitHub Pages 仅用于 **非商用个人研究与技术演示（Non-Commercial Research & Demo Only）**。
> - **不包含**任何来自 [`splat-model.deepmint.studio`](https://splat-model.deepmint.studio/)（`@aipixz`）的原站 `.spz` 模型、海报图或闭源源码（仅前端交互体验为洁净室原创重写）。
> - 本站在线展示的 13 套 3DGS 模型均为自建云端管线产物（1 套 `Google Flow Veo 3.1 Lite + pycolmap + gsplat` 真 360° 造型 + 12 套 `Apple ml-sharp` 单图空间 3DGS 造型），全部已逐条标注参考出处，**严禁用于商业产品、商业广告或盈利服务**。如原作者或权利方希望移除任一参考衍生展示项，请通过 GitHub Issue 联系，我们将在核实后立即下架。

---

## 1. 仓库资产与参考来源清单

| 路径 / 类别 | 数量 | 生成管线 / 原始来源 | 作者 / 权利归属 | 许可与合规边界 |
| --- | --- | --- | --- | --- |
| `public/models/flow360-xianxia01.spz` & `public/posters/flow360-xianxia01.jpg` | 1 | 参考造型来源：X 帖子 [`@jackchen1919/status/2136123433193017671`](https://x.com/jackchen1919/status/2136123433193017671)<br>重建管线：Google Flow 直立统一 → `Veo 3.1 Lite` 闭环 360° 环绕视频 → `pycolmap` + `gsplat` v6（有界 Sigmoid RGB + 72 视角视觉外壳裁剪）→ `splat-transform` `.spz` | 参考图来源 [`@jackchen1919`](https://x.com/jackchen1919)（怪侠一只驴）及原始生成方 | 仅限个人研究与非商用演示；不得用于商业用途 |
| `public/models/sc-*.spz` & `public/posters/sc-*.jpg`（10 套现代/高定造型：`sc-emerald-velvet` 等） | 10 | 参考造型来源：X 帖子 [`@jackchen1919/status/2128116724654301590`](https://x.com/jackchen1919/status/2128116724654301590)<br>生成模型：[`apple/ml-sharp`](https://github.com/apple/ml-sharp)（`sharp_2572gikvuh.pt`）+ `rembg` (`isnet-general-use`) + `splat-transform` | 模型权重：Apple Inc.<br>参考图来源：[`@jackchen1919`](https://x.com/jackchen1919) | **Apple 非商用研究许可**（见下方第 2 节与完整副本 [`APPLE_ML_SHARP_LICENSE_MODEL.txt`](./APPLE_ML_SHARP_LICENSE_MODEL.txt)），严禁商用 |
| `public/models/sc-republic-qipao-{a,b}.spz` & `public/posters/sc-republic-qipao-{a,b}.jpg` | 2 | 参考造型来源：X 帖子 [`@jackchen1919/status/2123347128764522990`](https://x.com/jackchen1919/status/2123347128764522990)<br>生成模型：[`apple/ml-sharp`](https://github.com/apple/ml-sharp) + `rembg` + `splat-transform` | 模型权重：Apple Inc.<br>参考图来源：[`@jackchen1919`](https://x.com/jackchen1919) | **Apple 非商用研究许可**（同上），严禁商用 |
| `scripts/generate_demo_splats.py`（可生成 4 套原创程序化演示雕塑） | 4 | 本仓库原创脚本程序化生成 | 本仓库作者 | MIT / 原创程序化演示资产，不含任何第三方模型或人像数据 |
| `public/mirror/*` & `public/catalog.local.json`（**已 `.gitignore`，严禁入库或公开发布**） | 本地可选 | [`https://splat-model.deepmint.studio/`](https://splat-model.deepmint.studio/) | 页面署名 [`@aipixz`](https://x.com/aipixz) | **绝不入库、绝不二次分发**；仅限本机个人学习预览 |

---

## 2. Apple Machine Learning Research Model 强制署名声明

> **Apple Machine Learning Research Model is licensed under the Apple Machine Learning Research Model License Agreement.**

完整协议原文随仓附带于 [`APPLE_ML_SHARP_LICENSE_MODEL.txt`](./APPLE_ML_SHARP_LICENSE_MODEL.txt)（源自 [`apple/ml-sharp` `LICENSE_MODEL`](https://github.com/apple/ml-sharp/blob/main/LICENSE_MODEL)）。依据该协议：`ml-sharp` 模型权重及任何衍生 3DGS 文件（`sc-*.spz`）仅限 **非商用科学研究与实验评估（Research Purposes）**，严禁任何商业开发、商业服务或以 Apple 名义背书宣传。

---

## 3. 核心开源依赖与工具来源

| 名称 | 仓库地址 | 许可协议 | 用途 |
| --- | --- | --- | --- |
| **PlayCanvas Engine** | [`https://github.com/playcanvas/engine`](https://github.com/playcanvas/engine) | MIT | WebGL2 `GSplat` 实时渲染与 `.ply`/`.sog`/`.spz` 解析 |
| **PlayCanvas splat-transform** | [`https://github.com/playcanvas/splat-transform`](https://github.com/playcanvas/splat-transform) | MIT | `.ply` → `.spz` v4 高倍压缩转换 |
| **fzstd** | [`https://github.com/101arrowz/fzstd`](https://github.com/101arrowz/fzstd) | MIT | 纯 JS ZSTD 解码（用于浏览器侧 SPZ v4 解压） |
| **gsplat** | [`https://github.com/nerfstudio-project/gsplat`](https://github.com/nerfstudio-project/gsplat) | Apache-2.0 | CUDA 3D Gaussian Splatting 可微光栅化与 `DefaultStrategy` 训练 |
| **COLMAP / pycolmap** | [`https://github.com/colmap/colmap`](https://github.com/colmap/colmap) | BSD-3-Clause | 多视角特征提取、匹配与稀疏运动恢复结构（SfM） |
| **rembg / IS-Net (`isnet-general-use`)** | [`https://github.com/danielgatis/rembg`](https://github.com/danielgatis/rembg) | MIT（代码）/ Apache-2.0（IS-Net 权重） | 单图前景抠图与 72 视角视觉外壳（Visual Hull）去噪 |
| **Apple ml-sharp** | [`https://github.com/apple/ml-sharp`](https://github.com/apple/ml-sharp) | Apple Research License（非商用） | 单图毫秒级空间 3DGS 生成 |
| **React / Vite / TypeScript / Lucide** | `react`, `vite`, `typescript`, `lucide-react` | MIT / Apache-2.0 / ISC | 前端交互框架与图标 |

---

## 4. 界面与交互设计致谢

展厅前端交互流程为 **clean-room（洁净室）原创重写**，功能规格参考了 [`https://splat-model.deepmint.studio/`](https://splat-model.deepmint.studio/)（[`@aipixz`](https://x.com/aipixz)）的公开交互体验；本仓库**不包含**原站任何混淆源码、`.spz` 模型、封面图或品牌商标资产。
