---
name: visual-motion-research
description: >-
  载体无关的视觉、造型、曲面、动画动力学、风格化渲染（NPR）与离线预生成烘焙的「定向调研与自进化飞轮」Skill。
  面对陌生或高门槛的视觉/动作/渲染/性能 case（生物解剖、自由曲面、机械连杆、2D-from-3D 风格化、艺术介质或性能烘焙）时，
  在动手实现前或盲审暴露短板时调用：先定向调研权威书籍、SIGGRAPH/GDC 论文与标杆源码，再提炼成载体无关的可执行不变量喂给执行器与 multi-session-flywheel。
---

# Visual, Motion & Rendering Research Flywheel

核心原则：**不要靠直觉硬编你不擅长的造型、曲面、动力学或渲染管线。先做载体无关的定向权威调研，将书籍/论文/标杆源码压制成可证伪硬不变量（Context, not control），用视觉与性能证据驱动飞轮迭代，验证后再沉淀。**

## 一、四轴盲区诊断（只调研有缺口的轴）

| 轴 | 核心问题 | 触发失真信号 |
| :--- | :--- | :--- |
| **Axis A · 解剖与机理** | 物体/生物真实怎么构成与折合？ | 形态失真、关节弯错方向、连杆靠目测凑长度或穿模 |
| **Axis B · 几何与连续性** | 刚体/NURBS/细分/SDF 如何无缝？ | 椭球拼接黑缝、曲面发硬、跨 90° 露馅变扁或跳层 |
| **Axis C · 律动与动力学** | 如何有重量、惯性、节奏与生命感？ | 线性匀速僵硬、打断跳变、60fps 过顺显数码味 |
| **Axis D · 介质与性能烘焙** | 如何兼得艺术质感与目标帧率预算？ | 3D 塑料感、描边乱切锯齿、实时着色器掉帧不可实战 |

## 二、五步按需调研协议

1. **锁定可证伪问题**：把模糊目标转成具体机理问题（如“羽区折叠如何避开直角肘”“离线烘焙序列帧如何保留动态打光”），禁止泛搜。
2. **按权威层级检索**：查 [references/source-taxonomy-and-queries.md](references/source-taxonomy-and-queries.md)，按 **权威专著 → SIGGRAPH/Eurographics → GDC 拆解 → 标杆作者源码** 检索，拒绝低质二创。
3. **压制《不变量卡片》（≤ 25 行）**：禁止把长综述直接塞给执行 worker，压缩为 3 块可执行契约：**Core Rules / Math**、**Explicit Anti-Patterns**、**Falsifiable Checks**（多视角自检 + 性能/内存上限）。
4. **接入盲审飞轮**：将卡片注入 `multi-session-flywheel` 的 `Owner_Focus` 与 `Done_When`，详见 [references/flywheel-integration.md](references/flywheel-integration.md)。
5. **实证后沉淀**：仅将真实多视角渲染与性能达标（`blocking == 0`）的方法反哺到领域知识包（如 [`2d-from-3d-motion-craft`](../2d-from-3d-motion-craft/SKILL.md)）。
