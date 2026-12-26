# 灵动岛 v18：连续采样与统一清晰度

2026-11-20。用户最新要求：中心的清晰度与玻璃边缘一致。

## 修正

v17 在半分辨率输入上把 9-tap 间隔拉到 12 个屏幕像素，也就是每隔
6 个输入纹素才取一次样。双线性过滤无法覆盖中间的空洞，横纵两遍
组合后出现格纹。删除 echo、单测通过和源码哈希一致均不能证明格纹消失。

v18 按输入纹素连续构造高斯核，每次双线性读取合并相邻两点，按权重和
归一化。半分辨率下采样、横向高斯、纵向高斯、全分辨率合成仍为四遍。

中心和边缘现在共同读取 `TEXTURE_0`，不再混用原图局部核与宽模糊图，
也不再叠加两个折射坐标的背景。默认 `blur = 4`：当前 3 倍 UI 缩放下，
高斯标准差约 2.53 个屏幕像素，接近旧边缘局部柔化核的 2.56 像素。
中心不再额外加深模糊；轮廓法线仍驱动边缘折射、色散与光照。

## 验证

- 实机：Windows OpenGL 1704×888，会话 `dcf12b8d4aa344429dfe062caefb661b`。
- 当前截图：`.runtime/liquid-glass-v18-unified-on.png`。
- 岛区域原尺寸裁图：`.runtime/liquid-glass-v18-unified-island.png`。
- 核验证：`.runtime/verify_liquid_dense_gaussian.py` 在 Chromium ANGLE 软件渲染
  中编译全部七种 material 变体，并实际渲染横纵条纹、亮条、纯色及零模糊。
  14 组结果相对 CPU 连续高斯参考的最大误差低于 0.0023（颜色范围 0～1）。
  旧核在周期条纹测试中仍有 1.0 的明暗振幅，不能正确低通。
- 当前游戏日志 Shader compile/link 错误为 0；157 项现有测试通过。
- 三个修改源码均与运行部署 SHA-256 一致。

本次视觉结论针对采样格纹和中心/边缘共用模糊，不代表与 Apple 原版像素一致。
Android 真机的着色器兼容性与性能尚未验证。

## 收缩态边缘加宽

同日按用户要求，将短边不超过 30 UI 单位的小胶囊，其倒角折射区域、
边缘捕获范围、光学厚度和柔和高光宽度统一放大 30%。短边从 30 到
60 UI 单位时用 smoothstep 回到原宽度，展开状态不额外放大。
中心和边缘仍共用原先的轻度高斯背景。
已重新部署并加载，当前收缩态为 270×75 像素，Shader 编译错误为 0。
实机截图：`.runtime/liquid-glass-compact-rim-loaded.png`（夜间雨天）。

## 统一曲面光泽

同日按用户要求，收缩和展开共用一套三维光照：从现有倒角法线计算
视线与光源的半角向量，产生主高光、较宽的柔和反光和更弱的对侧反光。
高光限制在曲面肩部；Fresnel 混合已有背景探针的颜色，内侧接触暗边仅
落在背光侧，不再围绕整圈描黑。未添加图片纹理或噪声层。

依据为 [Apple 的公开材质说明](https://developer.apple.com/videos/play/wwdc2025/219/)
和 [anuero/LiquidGlass 的 Metal 实现](https://github.com/anuero/LiquidGlass)。
这是 GLSL 光照近似，背景探针只有屏幕颜色，不能代替完整的环境反射贴图；
也没有接入真实设备姿态或 Minecraft 三维光源。

验证会话：`6b3baeebb7e749b5b60ec433ed5cbbf1`，Windows OpenGL，截图 1678×888。

- `.runtime/liquid-glass-gloss-compact-compare.png`：收缩态前后对比。
- `.runtime/liquid-glass-gloss-final-states.png`：两个状态的实机画面。
- `.runtime/check_liquid_gloss.py`：实际 GLSL 在三种灰度背景、两个尺寸下的六组
  渲染检查；轮廓外像素保持原样，两个尺寸的中心颜色一致，边缘存在反光。
- `.runtime/liquid-glass-gloss-check.json`：上述检查结果。
- 158 项现有测试通过；当前实机 Shader 编译/链接错误为 0。
- 源码与部署文件 SHA-256 一致：
  `C769E39970F5315B53C8734CFEDB0F069413A6C50D24D7F37E53E49EE2603523`。
