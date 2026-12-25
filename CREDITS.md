# 素材来源、开源依赖与合规声明 (Credits & Compliance)

本文档列明本项目代码、内置演示素材、本地可选私有镜像与实验性 3DGS 生成产物的全部原始来源、仓库地址与许可协议，以规避版权与商用合规风险。

> **公开仓库合规状态**：本公开分支（`lumina-3dgs`）**仅包含原创代码与 4 个原创程序化演示模型**（`scripts/generate_demo_splats.py` 生成），**不包含**任何第三方人像素材、原站镜像或受非商用研究协议约束的 `ml-sharp` 生成产物。后续若自行导入第三方人像或 `ml-sharp` 衍生模型，请切回私有仓库或遵守下方对应协议。

---

## 1. 已有资源与资产来源

| 资源路径 / 类别 | 原始来源 | 作者 / 权利归属 | 许可与合规边界 |
| --- | --- | --- | --- |
| `public/models/{champagne-silk,emerald-velvet,celadon-qipao,obsidian-coat}.ply` & `public/posters/*.jpg` | 本仓库原创脚本 `scripts/generate_demo_splats.py` 程序化生成 | 本仓库作者 | 原创程序化演示资产，不含任何第三方模型或人像数据 |
| `public/mirror/*` & `public/catalog.local.json`（**已 `.gitignore`，严禁入库或分发**） | [`https://splat-model.deepmint.studio/`](https://splat-model.deepmint.studio/) | 页面署名 [`@aipixz`](https://x.com/aipixz) | **仅限本机个人非商用学习预览**；严禁提交至 GitHub、二次分发或商用 |
| 外部参考人像输入（存放于私有 Google Drive `09_splat_assets/`） | X 帖子 [`https://x.com/jackchen1919/status/2136123433193017671`](https://x.com/jackchen1919/status/2136123433193017671) 及 [`@jackchen1919`](https://x.com/jackchen1919) 公开多图帖（完整单帖 URL 与 `post_id` 见 Drive 内 `manifest.json`） | [`@jackchen1919`](https://x.com/jackchen1919)（怪侠一只驴）及原始生成方 | 仅作个人研究与效果测试；若需公开展示或商用，须先取得原作者书面许可 |
| 由 `Apple ml-sharp` 生成的 `sc-*.spz` 3DGS 模型 | 模型仓库：[`https://github.com/apple/ml-sharp`](https://github.com/apple/ml-sharp)<br>权重：`https://ml-site.cdn-apple.com/models/sharp/sharp_2572gikvuh.pt` | Apple Inc. | **非商用研究许可**（见下方 Apple 强制署名声明）；不得用于商业产品或服务 |
| 由 `Microsoft TRELLIS` 生成的 `tr-*.spz` 3DGS 模型（如接入） | 模型仓库：[`https://github.com/microsoft/TRELLIS`](https://github.com/microsoft/TRELLIS)<br>权重：[`microsoft/TRELLIS-image-large`](https://huggingface.co/microsoft/TRELLIS-image-large) | Microsoft | **MIT License**（注意输入人像本身的版权边界仍需独立合规确认） |

---

## 2. Apple Machine Learning Research Model 强制署名声明

> **Apple Machine Learning Research Model is licensed under the Apple Machine Learning Research Model License Agreement.**

依据 [`apple/ml-sharp` `LICENSE_MODEL`](https://github.com/apple/ml-sharp/blob/main/LICENSE_MODEL)：该模型及基于其创建的模型衍生品仅限 **非商用科学研究与实验测试（Research Purposes）**，严禁任何商业开发、商业服务或以 Apple 名义背书宣传。

---

## 3. 核心开源依赖与工具来源

| 名称 | 仓库地址 | 许可协议 | 用途 |
| --- | --- | --- | --- |
| **PlayCanvas Engine** | [`https://github.com/playcanvas/engine`](https://github.com/playcanvas/engine) | MIT | WebGL2 `GSplat` 实时渲染与 `.ply`/`.sog`/`.spz` 解析 |
| **PlayCanvas splat-transform** | [`https://github.com/playcanvas/splat-transform`](https://github.com/playcanvas/splat-transform) | MIT | `.ply` → `.spz` 高倍压缩转换 |
| **fzstd** | [`https://github.com/101arrowz/fzstd`](https://github.com/101arrowz/fzstd) | MIT | 纯 JS ZSTD 解码（用于 SPZ v4 解压） |
| **rembg / IS-Net (`isnet-general-use`)** | [`https://github.com/danielgatis/rembg`](https://github.com/danielgatis/rembg) | MIT（代码）/ Apache-2.0（IS-Net 权重） | 单图前景抠图与 alpha 投影剥离背景 |
| **React / Vite / TypeScript / Lucide** | `react`, `vite`, `typescript`, `lucide-react` | MIT / Apache-2.0 / ISC | 前端交互框架与图标 |

---

## 4. 界面与交互设计致谢

展厅前端交互流程为 **clean-room（洁净室）原创重写**，功能规格参考了 [`https://splat-model.deepmint.studio/`](https://splat-model.deepmint.studio/)（[`@aipixz`](https://x.com/aipixz)）的公开交互体验；本仓库**不包含**原站任何混淆源码、`.spz` 模型、封面图或品牌商标资产。

---

## 5. 公开发布前检查清单（如需改为 Public）

1. 移除所有源于 `@jackchen1919` 等第三方的海报图与衍生 `.spz` / `.ply` 模型，仅保留 `scripts/generate_demo_splats.py` 生成的原创程序化演示模型或您拥有完整版权的自有素材。
2. 移除任何由 `Apple ml-sharp`（非商用研究许可）生成的衍生文件（或明确保持非商用研究用途并附带完整 `LICENSE_MODEL` 副本与署名）。
3. 确认 `.gitignore` 生效且历史提交中不存在 `public/mirror/`、`public/catalog.local.json` 或任何 API Key / Token。
