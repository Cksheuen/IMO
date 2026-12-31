# 与 `multi-session-flywheel` 的联动协议

本文件定义飞轮协调器（Coordinator）如何在 **事前（Step 1）**、**事中遇阻（Step 4–5）** 和 **事后沉淀（Step 6）** 按需调度 `visual-motion-research`，让飞轮具备自我查书、自我纠偏与自我进化的能力。

---

## 一、三类自动触发时机

### 1. 事前预防（Flywheel Step 1 · 锁定 Stage Spec 前）
当任务满足以下任一特征且本地已有 Skill 尚未覆盖该具体主体/风格时，Coordinator 先派一个只读 `research` 子 agent（或主会话做 2–3 次精准检索）跑完 4 轴诊断，再落盘 `Owner_Focus` 与 `Done_When`：
- 涉及复杂生物/人体/植物解剖或非对称有机曲面；
- 涉及特定真实机械机构（连杆、齿轮、折纸、液压、布料）；
- 涉及特定艺术介质风格（水彩、木刻、法漫、像素+动态打光、定格黏土）；
- 涉及严苛目标运行时性能预算（移动端/游戏同屏多实例/低 GPU 占用）。

### 2. 盲审遇阻升级（Flywheel Step 4–5 · Blind Review 报 `P0/P1` 时）
当 Blind Reviewer（特别是 Track 2 开发者共情自审）标出结构性、视觉性或性能性阻塞项时，**禁止让 Rework Producer 凭感觉盲改参数重试**。按症状映射到对应调研轴，先做一次定向升级调研再派 Rework：

| Blind Review 暴露的症状 | 触发调研轴 | 调研动作 |
| :--- | :--- | :--- |
| “造型像拼装积木/鸡翅/火腿肠”、“关节有奇怪黑圈” | **Axis A + B** | 查真实生物解剖书/羽区结构 + 连续曲面表达（`smin`/`sdVesicaSegment`/放样/细分） |
| “转动视角扁成纸片/跳层穿模/背面裁切” | **Axis B** | 查 3D 空间表达、BSP 分隔面、绕序校验、包围体步进安全规则 |
| “动作像木头人/机械滑块/太数码顺滑” | **Axis C** | 查迪士尼 12 法则、二阶动力学 ODE、FABRIK IK、拍二抽帧与速度拖影 |
| “有 3D 塑料感/线条狗牙/缺少手绘质感” | **Axis D（视觉）** | 查 NPR 描边算子（Roberts Cross/Sobel/Suggestive Contours）、`gl.NEAREST` 材质通道、介质后处理（Kuwahara/网点/排线） |
| “画质达标但帧率暴跌，不能进真实游戏/客户端” | **Axis D（性能/预生成）** | 查离线烘焙与预生成方案（Sprite+Normal Map、Octahedral Impostors、Dual Contouring 低模骨骼、3D 纹理 SDF 砖块） |

### 3. 实证后沉淀（Flywheel Step 6 · `blocking == 0` 收口时）
只有当本次调研提炼的方案已经通过**真实多视角渲染目视核对**或**性能实测**后，才执行沉淀：
- 载体无关的通用原则与红线 → 补充到对应领域 Skill（如 `2d-from-3d-motion-craft/references/`）或新建独立领域参考；
- 新发现的权威书籍/论文/检索词 → 追加到 `visual-motion-research/references/source-taxonomy-and-queries.md`；
- 禁止把未经视觉/性能验证的纸面方案写入长期 Skill。

---

## 二、Coordinator → Producer 的《调研不变量卡片》模板（≤ 25 行）

传递给 fresh Producer 和 Blind Reviewer 的调研产出必须精炼、载体无关、可直接验收：

```markdown
## Research Brief: <主题> [Axes: A/B/C/D]
- **Authoritative Sources**: <书名/论文/GDC 演讲/作者，仅列实际查阅过的>
- **Structural & Math Invariants (Must Hold)**:
  1. <载体无关的结构规则或精确公式>
  2. <渲染/动力学/性能预算硬约束>
- **Explicit Anti-Patterns (Forbidden)**:
  - <禁止项 1，如：禁止分离椭球硬拼导致关节黑环>
  - <禁止项 2，如：禁止在生产运行时裸跑全屏重型 raymarch>
- **Verification Gates (Feed into Done_When / Owner_Focus)**:
  - Visual: <需渲染并目视检查的关键相位与视角列表>
  - Performance / Asset: <目标载体或预生成产物的耗时/面数/贴图体积上限>
```
