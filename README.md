# LUMINA 3DGS — Interactive 3D Fashion Showroom

在线演示：[`https://huoliren2010.github.io/lumina-3dgs/`](https://huoliren2010.github.io/lumina-3dgs/)

100% 原创洁净室（clean-room）实现的交互式 **3D Gaussian Splatting（3DGS）时尚展厅**，基于 **React 19 + Vite + TypeScript + PlayCanvas GSplat**，支持 `.spz` / `.sog` / `.ply` / `.splat` 全格式实时渲染、预设机位、双背景主题、操控设置、画廊筛选、PWA 以及**上传人物图片生成新 3DGS / 本地导入**工作流。

## 快速启动（仅查看与本地导入，零显卡依赖）

```bash
cd splat_showroom
npm install
npm run dev
```

打开浏览器访问终端输出的地址（默认 `http://localhost:5178`）。

- 内置 4 套原创程序化雕塑 3DGS 演示造型（位于 `public/models/*.ply` + `public/posters/*.jpg`），可由 `npm run gen:demo` 重新生成。
- 支持直接将任意 `.spz` / `.sog` / `.ply` / `.splat` 文件**拖进网页舞台**或通过右上角「**+ 生成 / 导入**」即时预览，并一键导出更新后的 `catalog.json`。

## 已实现的全部展厅功能

- **PlayCanvas GSplat 引擎**：原生解析 `.ply` / `.sog` + 官方 `SpzParser` 解析 Niantic `.spz`（v3 Gzip 开箱即用；v4 ZSTD 可将 `zstd.wasm.js` / `zstd.wasm.wasm` 放入 `public/wasm/`）+ 内置 `.splat` 内存转换。
- **双展示模式**：`full-3d`（全视角自由仰俯与 360°）与 `orbit-360`（水平环拍，自动锁定最佳仰俯角范围）。
- **平滑加载体验**：启动闪屏、顶部细进度条、流式下载百分比与解码状态、封面图（Poster）渐隐过渡、报错重试按钮。
- **机位与操控**：全景 / 近颜 / 背面预设平滑过渡、优雅微转（自动旋转，拖拽时自动暂停、`Space` 切换）、黑曜石棚拍/暖灰白画廊双主题、左右切换（支持键盘 `←` / `→`）、双击/`R` 复位、`?look=<id>` 深链同步。
- **操控设置面板（`localStorage` 持久化）**：滚轮模式（缩放 / 移轴）、左键与双指模式（左键旋转 / 左键平移）、缩放速度滑块（`0.4×–2.5×`）、贴脸查看（解除最小安全距）、机位 JSON 复制按钮（本地/内网默认可见，公网需手动或 `?debug=1` 开启）。
- **全系列画廊与胶片条**：底部缩略图胶片条、全屏系列筛选画廊 Overlay。
- **PWA 支持**：内置 `manifest.webmanifest`、iOS 安全区适配。

## 替换人物图片生成新的 3DGS（硬件配置说明）

启动可选后端服务（供「+ 生成 / 导入 → 人物图片生成 3DGS」调用）：

```bash
npm run server   # 默认监听 http://127.0.0.1:8788
```

### 3 条路线与配置要求

| 路线 | 效果定位 | 推荐硬件 | 许可 |
| --- | --- | --- | --- |
| **Apple `ml-sharp`** | 单张图 `<1 秒` 转空间 3DGS `.ply`，适合正面/小幅环拍 | Apple Silicon M1–M4（含本机 M3 16GB MPS）或任意 NVIDIA GPU | **非商用研究许可** |
| **Microsoft `TRELLIS`** | 单张图生成**真 360° 3DGS** `.ply`（也可出 `.glb`） | **NVIDIA GPU ≥16–24GB 显存**（Colab `L4` / `A100` / `RTX 4090`） | **MIT（可商用）** |
| **多视图环拍 + COLMAP + 3DGS/Brush** | 超写实高定服饰全 360° 最高画质（生产级） | 36–66 张一致视角照片/AI环拍图 + NVIDIA GPU（16–24GB+）+ `SuperSplat` 清理噪点 | 开源组合 |

> **SPZ 压缩建议**：安装 `npm i -g @playcanvas/splat-transform` 后，`generate_server.py` 与 `colab_generate_splat.py` 会自动把 `.ply` 压缩为 `.spz`（体积约缩小 10 倍，适合网页端秒开）。

### Colab / 云端 GPU 运行示例

```bash
# 1) 在 Colab L4/A100 上生成 360° 3DGS 并自动压成 .spz
python3 server/colab_generate_splat.py --engine trellis --input hero.png --out ./splat_out

# 2) 或者使用极速 ml-sharp
python3 server/colab_generate_splat.py --engine sharp --input hero.png --out ./splat_out
```

生成完下载 `.spz` / `.ply`，拖入前端「**+ 生成 / 导入 → 导入已有模型**」（注意：`ml-sharp` / `COLMAP` 产出通常勾选 `Y-Down` 朝向）。

## 生产构建

```bash
npm run build
npm run preview
```

## 素材来源与合规声明

所有内置演示模型、第三方测试人像（如 `@jackchen1919`）、本地可选私有镜像（`splat-model.deepmint.studio` / `@aipixz`，已 `.gitignore` 不入库）、生成模型（Apple `ml-sharp` 非商用研究许可 / Microsoft `TRELLIS` MIT）与核心开源库的完整来源与许可声明，请见 [`CREDITS.md`](./CREDITS.md)。

> **Apple Machine Learning Research Model is licensed under the Apple Machine Learning Research Model License Agreement.** 如使用 `ml-sharp` 产物，仅限非商用研究与实验用途；如需公开发布或商用，请先按 `CREDITS.md` 第 5 节移除第三方人像及受限衍生资产。
