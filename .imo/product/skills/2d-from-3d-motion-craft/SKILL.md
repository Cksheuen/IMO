---
name: 2d-from-3d-motion-craft
description: >-
  以「2D 平面视觉 × 3D 空间运动」为核心的交互式工程/生物动画与风格化渲染指南。
  当用户要求制作可折叠物理结构演示、产品正投影交互展示、纯 2D 画风但支持 360° XY 平面旋转的角色或生物动画、
  SDF 光滑有机建模、二阶动力学/拍二抽帧动作，或法漫/水彩 Kuwahara/漫画网点/钢笔版画等 2D 介质后处理时使用。
---

# 2D-from-3D Motion & Rendering Craft

核心理念：**给依据，不定做法（Context, not control）**。视觉追求极简、锐利、无 3D 塑料感的 2D 编辑插画质感，底层空间变换、遮挡、动力学与预生成烘焙严格按真实三维与力学求解。

> **载体无关**：算法不绑定 HTML/WebGL，可直接迁移到 Unity (HLSL)、Godot (GDShader)、Metal (MSL)、Vulkan/wgpu (WGSL)、Blender 离线管线或原生 2D 引擎；遇到未覆盖的新生物/机理/画风时，先调用 [`visual-motion-research`](../visual-motion-research/SKILL.md) 做按需调研。

## 一、架构与性能选型矩阵（L1–L4 + 预生成烘焙）

| 档位 | 适用场景 | 首选方案 | 参考手册 |
| :--- | :--- | :--- | :--- |
| **L1-Rigid** | 机械/工业结构（折车、折梯、灯臂） | 毫米正投影 + 解析连杆 + 双描边 `T()` + 双平面 BSP | [rigid-2d-ortho-and-bsp.md](references/rigid-2d-ortho-and-bsp.md) |
| **L1-Organic-Proto** | 1–2 个有机生物原型（~40–60 图元） | 3-Pass SDF Raymarch + `smin` + 屏幕空间墨线 | [organic-sdf-and-iq-sculpting.md](references/organic-sdf-and-iq-sculpting.md) |
| **L2-Native-Perf** | 高精度 × 高性能原生客户端/多角色 | SDF/Blender 离线雕塑 → Dual Contouring 低模 + MRT NPR，或离线烘焙 Sprite Atlas + Normal Map | [pregeneration-and-baking.md](references/pregeneration-and-baking.md) |
| **L3-Native-SDF** | 运行时实时有机融变原生引擎 | Metal/Vulkan/wgpu Compute + 稀疏 3D 纹理 SDF 砖块 + 代理包围盒 | [pregeneration-and-baking.md](references/pregeneration-and-baking.md) |
| **L4-UI-2D** | 固定视角 UI 状态机，无 360° 旋转 | Rive / Spine 或 2D 参数化骨骼 | — |

## 二、核心铁律与反模式（实测验证）

1. **物理毫米坐标系（SSOT）**：机械与场景统一用真实毫米坐标（`z=0` 或 `y=0` 地面），标尺、读数与收纳对比全部由同一运动学函数导出，严禁手工凑像素。
2. **禁止离散椭球拼接有机生物**：绝不用分离椭球 + Inverted-Hull 拼角色（接缝出黑圈）；用 `smin` 光滑并集融合躯干/头颈/翼根、`sdVesicaSegment` 做羽翼/叶片、`smax` 负空间雕眼窝与眼睑。
3. **SDF 四条工程红线**：包围体早退返回 `dBound`（禁 `1e5`）；非均匀缩放乘 `min(sx,sy,sz)` 保持 Lipschitz ≤ 1；材质 ID 缓冲必须 `NEAREST`（禁 `LINEAR`）；有机体内部禁画法线折棱线。
4. **放样绕序校验**：程序化 3D 放样用 `dot(cross(side, up), tang) > 0` 校验右手 CCW 外法线，防局部翻面发黑。
5. **物理动力学 + 手绘节奏**：用二阶动力学 ODE（`f, ζ, r`）驱动次级惯性；配拍二抽帧（角色 12fps + 镜头 60fps）与高速 Smear 消除数码味。

细节见 [references/motion-and-2d-medium-shaders.md](references/motion-and-2d-medium-shaders.md) 与上表各专项手册。
