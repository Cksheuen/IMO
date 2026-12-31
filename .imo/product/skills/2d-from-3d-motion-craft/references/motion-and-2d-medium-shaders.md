# 活体动作动力学与可插拔 2D 艺术介质后处理

提炼自 **t3ssel8r 二阶动力学**、**迪士尼 12 法则（*Happy Jumping*）**、***Guilty Gear* / *Spider-Verse* 拍二抽帧** 与 **各向异性 Kuwahara / 半调 / 交叉排线渲染**。

## 1. 二阶动力学（Second-Order Dynamics）

用 3 个物理直觉参数替代硬编码时间衰减：`f`（固有频率 Hz）、`z`（阻尼比 `ζ`，`<1` 有弹跳回弹）、`r`（初响应，`<0` 自动产生蓄力反作用、`>1` 自动产生过冲）。

```js
class SecondOrder {
  constructor(f, z, r, x0 = 0) {
    this.k1 = z / (Math.PI * f);
    this.k2 = 1 / ((2 * Math.PI * f) ** 2);
    this.k3 = (r * z) / (2 * Math.PI * f);
    this.xp = x0; this.y = x0; this.yd = 0;
  }
  step(dt, x) {
    if (dt <= 1e-5) return this.y;
    const xd = (x - this.xp) / dt;
    this.xp = x;
    const k2s = Math.max(this.k2, dt * dt / 2 + dt * this.k1 / 2, dt * this.k1);
    this.y += dt * this.yd;
    this.yd += dt * (x + this.k3 * xd - this.y - this.k1 * this.yd) / k2s;
    return this.y;
  }
}
```

典型身体部位参数分工：
- **重心 / 起跳高度**：`f = 4.2, z = 0.52, r = 0.4`（利落落地 + 轻缓冲）；
- **头部滞后**：`f = 3.4, z = 0.45, r = -0.3`（天然蓄力反倾 + 滞后追赶）；
- **软组织次级跟随（喉囊、冠羽、布料、尾巴）**：`f = 2.8, z = 0.28, r = 1.2`（落地后“duang”地晃两下）；
- **受力机械反冲（踏板/梯架微颤）**：`f = 5.5, z = 0.35, r = 0.5`。

## 2. 消除 3D 数码味的 3 个动作法则

1. **体积守恒挤压拉伸（Squash & Stretch）**：围绕脚底支撑点做 `ps.z /= sy; ps.xy *= sqrt(sy);`，距离乘 `min(sy, 1/sqrt(sy))`。起跳前蓄力压扁 `0.84×` → 腾空拉伸 `1.17×` → 落地回弹。
2. **拍二抽帧（Animating on Twos）**：角色姿态 `poseT` 按 `12fps`（每 `1/12s` 步进一次）更新，**相机 360° 旋转与屏幕渲染保持 `60fps`**，兼具手绘作画停顿感与现代交互丝滑感。
3. **速度拖影（Smear）与持续微生命（Idle Life）**：高速运动时按速度 `vz` 轻微切变 SDF 后侧产生拖影；静止时保留独立 `elapsed` 驱动的慢呼吸（`sin(t * 2.3)`）与周期快眨眼（每 `3.5s` 眨 `0.14s`）。

## 3. Pass 3 可插拔 4 种 2D 艺术介质配方

均基于 Pass 2 输出的 `rtCol (RGB=纯净填色, A=抗锯齿墨线遮罩)` + `rtGeo (R=明暗与AO, G=matId)`：

| 介质风格 | 核心算法要点 | 视觉特征 |
| :--- | :--- | :--- |
| **① 法漫 Ligne Claire / *Sable*** | `col *= 0.985 + 0.03 * paperGrain`，再叠加均匀深炭黑 `ink` | 高纯度平面色块 + 极轻印刷纸感 + 干净锐利线条 |
| **② 水彩绘本（Kuwahara）** | 轻微 UV 流体扰动 → **4 象限 Kuwahara 最小方差笔触滤波** → 沿 `ink` 边缘做 `edgePool` 湿画法颜料加深 → 乘冷压纸纹 → 叠柔和棕炭铅笔线 | 饱满笔触不糊边缘，带真实水彩纸凹凸与湿边沉淀 |
| **③ 漫画网点（*Spider-Verse* Halftone）** | 屏幕像素旋转 45° 分网格，按主体暗度 `1 - shd` 映射圆点半径（跳过眼睛与亮灯），提饱和度 + 加粗漫线 | 360° 旋转时印刷网点稳贴 2D 纸面，冲击力极强 |
| **④ 钢笔版画（Cross-Hatch）** | 暖白旧报纸底 + 仅保留 1–2 个高饱和点缀色 + 暗部叠 `45° / -45°` 双层钢笔排线，深色块反白刻木刻刀痕 | 复古期刊/铜版书插图质感 |
