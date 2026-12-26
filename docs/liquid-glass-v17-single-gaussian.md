# 灵动岛 Liquid Glass v17：去除重影的单一高斯模糊

编写日期：2026-11-20。

> 后续放大检查推翻了本页“连续软边”的视觉结论：v17 的 9-tap 间隔
> 为 12 个屏幕像素，仍会产生格纹。以 `liquid-glass-v18-unified-blur.md`
> 的修正、实机截图及用户要求的统一清晰度为准。

## 问题定位

用户截图中的重影不是帧拖影。v15 同时存在三个来源：

1. 主体把深层 mip frost 与约 14 px 的局部模糊直接按比例混合，
   同一棵树因此同时拥有宽、窄两套软边；
2. 边缘 echo 从反向坐标再取一次背景，形成另一张错位背景；
3. 全分辨率 9-tap 局部核的采样点稀疏，在高对比树冠上会留下
   方向性尾巴。

继续增加模糊只会把这些轮廓一起涂开，不能消除重影。

## 当前实现

`hp_dynamicisland_liquid_glass_blur` 现在只保留四遍：

1. 1/2 分辨率 4-tap tent 下采样；
2. 1/2 分辨率横向 9-tap Gaussian；
3. 1/2 分辨率纵向 9-tap Gaussian；
4. 全分辨率 Liquid Glass 合成。

主体只读取这一张两遍高斯背景，不再与深层 frost 或另一尺度的局部纹理
混合。默认模糊参数从 `24` 调到 `32`，保留 iOS Regular 的强柔化量感。
旧的反向 echo 已删除。

边缘仍从原背景做 9-tap 局部柔化，再施加 SDF 法线、Snell 折射、
RGB 色散和 Fresnel；因此玻璃外缘保持弯曲与厚度，但不会露出清晰放大镜
式的原画面边缘。

## 实机证据

- `.runtime/liquid-glass-v17-gaussian-land-on-aligned.png`
- `.runtime/liquid-glass-v17-gaussian-land-off-aligned.png`
- `.runtime/liquid-glass-v17-gaussian-land-ab-2x.png`
- `.runtime/liquid-glass-v17-gaussian-land-crops-4x.png`
- `.runtime/liquid-glass-v17-gaussian-evidence.json`

验证会话：`b421732f219f4e0baa64cc4434388e96`。

岛内 ON/OFF 平均绝对差为 `15.557`，`89.645%` 像素差值超过 3；
岛外静态区域 `99.866%` 像素完全不变。放大图中树冠、方块阶梯和岸线
只剩一套连续高斯软边，没有再出现两层错位轮廓。

## 验证边界

- Windows OpenGL `1704 x 888` 实机通过；
- 157 项自动化测试通过；
- Shader compile/link 错误日志为 0；
- 源码与 `.mcpy/runtime/assembled` 哈希一致；
- 移动端性能和像素级一致性尚未在目标 Android 设备验证。

v17 fragment SHA-256：
`E7975542A90E0E3AC84AB1AF78EE4B5D96EA71913012E79B6FE482ADBCC4D2F9`

v17 `liquid_glass.py` SHA-256：
`BB70B9AE6974B1B6749091CBB5B81F86E87563028F562E0C485C2DB06ECC55B2`
