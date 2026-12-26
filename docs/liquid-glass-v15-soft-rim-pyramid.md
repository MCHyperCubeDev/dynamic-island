# 灵动岛 Liquid Glass v15：柔化边缘与 mip frost

编写日期：2026-11-20。

> 本版主体混用 medium local blur 与深层 frost，并保留反向 echo，
> 会在高对比树冠和方块边缘形成第二层轮廓。当前实现以
> `liquid-glass-v17-single-gaussian.md` 为准。

## 顺序结论

Apple 风格实现不是把整块液态玻璃放在一次全局模糊之前或之后，
而是同时使用两个背景层：

1. 玻璃主体采样已经模糊的低频背景；
2. 边缘透镜使用较浅的局部柔化背景、较大的折射位移和 RGB 色散；
3. 两者按距离边缘的深度混合，内部最终进入深层 frost。

本地参考 `v3-github-anuero` 的 `lg_glass` 同时读取 `sharpTex` 和
`blurTex`。另一个参考实现也明确先建立 blur 背景，再用折射坐标采样。
如果边缘直接读取原画面，会得到透明放大镜；如果边缘也只读取深层 frost，
折射和色散又会被吞掉。因此 v15 使用中等柔化的边缘。

## 当前管线

背景金字塔：

1. `1/2` 分辨率 4-tap tent 下采样；
2. `1/4` 分辨率 4-tap tent 下采样；
3. `1/8` 分辨率 4-tap tent 下采样；
4. `1/8` 分辨率横、纵 9-tap Gaussian；
5. `1/4`、`1/2` 分辨率 9-tap tent 重建；
6. 全分辨率 Liquid Glass 合成。

最终玻璃：

- 边缘使用原画的三通道 9-tap 局部柔化，并施加完整折射和色散；
- 主体把金字塔 frost 与 9-tap 中等局部模糊按 `52% / 48%` 混合；
- 中等局部模糊保留树冠、岸线和海面的连续大形，底层 frost 消除块状边缘；
- 深层 frost 的折射位移按 35% 采样；
- 外缘仍混入 32% 深层 frost，避免出现清晰边缘；
- 阴影、环境光、echo 和高光继续读取低频 frost。

## 实机证据

- `liquid-glass-v15c-medium-local-on.png`
- `liquid-glass-v15c-medium-local-off.png`
- `liquid-glass-v15c-island-ab-2x.png`

同机位岛区域的 ON/OFF 平均绝对差为 `14.891`，`85.646%` 像素差值超过 3。
实机画面没有 1/8 分辨率方格；树冠、海面和沙岸保留连续的大尺度明暗，
内部保留中等程度的树冠大形；边缘能看到透镜弯曲，但没有原画面的清晰方块细节。

## 验证边界

- Windows OpenGL `1704 x 888` 已实机加载；
- shader 日志未出现 compile/link error；
- 157 项自动化测试通过；
- 移动端性能与 iOS 真机像素一致性尚未在目标设备验证。

v15 final fragment SHA-256：
`229B64BD656D9F9F4924A5182B0A1BA0B1EA49911AAB30E625D3F68CA7574E8E`
