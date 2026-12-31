# 权威资料地图与精准检索词库（按 4 轴索引）

调研时优先查**第一手专著、顶会论文、工作室 GDC 演讲和原作者源码**，提炼可证伪的结构规则与数学公式，而不是泛泛总结概念。

---

## Axis A · 实体结构、生物解剖与机械机理

| 细分领域 | 权威书目 / 资料 | 核心可提炼概念 | 推荐检索词模式 |
| :--- | :--- | :--- | :--- |
| **鸟类与翼羽结构** | *The Laws Guide to Drawing Birds*（John Muir Laws） | 羽区（Pterylae）、覆羽四层（Coverts）、飞羽分块、小翼羽（Alula） | `"John Muir Laws" feather tracts wing anatomy coverts primaries` |
| **动物动态与流势** | *FORCE: Animal Drawing*（Michael Mattesi）<br>*Complete Guide to Animal Anatomy*（Gottfried Bammes） | 动作线（Line of Action）、韵律与连续性（Rhythm & Continuity）、肌肉群块面 | `"Michael Mattesi" FORCE rhythm continuity animal anatomy` |
| **工业透视与曲面剖面** | *How to Draw*（Scott Robertson） | 纵横剖面线（Cross-Contour Sections）、中心线建构、透视镜像 | `"Scott Robertson" "How to Draw" cross contour section curves` |
| **平面/空间连杆机械** | *Mechanisms and Mechanical Devices Sourcebook*（Neil Sclater） | 四连杆解析解、死点自锁（Toggle Dead-Center）、正交余弦投影 | `four bar linkage kinematics circle intersection dead center toggle` |
| **平面版式与视觉传达** | 《设计入门教室》四册 / `design-principles` | 让产品自身图形/卖点做主视觉、共享 1:1 物理比例尺、少色少线宽 | `editorial technical illustration orthographic scale comparison` |

---

## Axis B · 几何表达、曲线连续性与隐式曲面

| 细分领域 | 权威书目 / 论文 / 作者 | 核心可提炼概念 | 推荐检索词模式 |
| :--- | :--- | :--- | :--- |
| **自由曲线与曲面数学** | *Curves and Surfaces for CAGD*（Gerald Farin）<br>*The NURBS Book*（Piegl & Tiller）<br>Raph Levien（Euler Spirals / Clothoids） | $G_0/G_1/G_2$ 曲率连续、蒙皮放样（Lofting/Skinning）、曲率梳检查 | `"Gerald Farin" G2 curvature continuity lofting CAGD` |
| **有机 SDF 雕塑与原语** | **Inigo Quilez**（`iquilezles.org`：*Distance Functions*、*Happy Jumping* `3lsSzf`、*Selfie Girl* `WsSBzh`） | `smin`/`smax` 光滑布尔、`sdVesicaSegment`、`sdStick`/`sdBezier`、负空间五官雕刻、Lipschitz ≤ 1 约束 | `site:iquilezles.org sdVesicaSegment OR sdBezier OR smin color blending` |
| **大规模 SDF 空间加速** | Media Molecule ***Dreams*** 架构演讲<br>Ju et al.（SIGGRAPH 2002 *Dual Contouring*） | BVH / 稀疏体素砖（Sparse Brick Map）、代理包围盒（Proxy Mesh）、Dual Contouring 保硬棱提模 | `"Media Molecule" Dreams SDF brick map OR "Dual Contouring" Hermite` |
| **纯 2D 矢量无穿模排序** | 经典平行平面 BSP + 解析凸体背面剔除 | 静态分隔面（如 `Y = ±W/2`）+ `dot(N, V) > 0` | `orthographic 3D to 2D SVG painter algorithm separating plane BSP` |

---

## Axis C · 动作律动、程序化动力学与 IK

| 细分领域 | 权威书目 / 演讲 / 算法 | 核心可提炼概念 | 推荐检索词模式 |
| :--- | :--- | :--- | :--- |
| **传统动画黄金法则** | *The Animator's Survival Kit*（Richard Williams）<br>*The Illusion of Life*（Disney 12 Principles） | 预备动作（Anticipation）、体积守恒挤压拉伸、跟随与重叠（Follow-Through）、弧线运动 | `"Animator's Survival Kit" anticipation follow through overlapping action` |
| **实时物理弹簧动力学** | **t3ssel8r**（*Second-Order Dynamics*） | 3 参数二阶微分方程 `f, ζ, r`（自然滞后、蓄力反作用 `r<0`、过冲回弹），任意打断不断层 | `"Second Order Dynamics" procedural animation t3ssel8r f z r` |
| **高效链式逆向运动学** | Aristidou & Lasenby（*FABRIK*, 2011） | 前后迭代几何求解、无万向节锁、适配多节长颈/触手/复杂地形落脚 | `FABRIK inverse kinematics constraints multi joint chain` |
| **3D 做出 2D 作画节奏** | **Jun'ya Motomura**（*Guilty Gear Xrd/Strive* GDC）<br>*Spider-Verse* 技术分享 | 拍二抽帧（Animating on Twos: 12fps 角色 + 60fps 镜头）、速度拖影帧（Smear Frames）、手修顶点法线 | `"Guilty Gear" Motomura GDC "animating on twos" smear frames custom normals` |

---

## Axis D · 非真实感渲染（NPR）、艺术介质与预生成烘焙

| 细分领域 | 权威书目 / 论文 / 案例 | 核心可提炼概念 | 推荐检索词模式 |
| :--- | :--- | :--- | :--- |
| **NPR 理论与线稿提取** | *Non-Photorealistic Rendering*（Gooch & Gooch）<br>DeCarlo et al.（SIGGRAPH 2003 *Suggestive Contours*）<br>Judd et al.（SIGGRAPH 2007 *Apparent Ridges*） | Gooch 冷暖色相明暗、深度+法线+材质 ID 的 Roberts Cross / Sobel 描边、暗示轮廓与表观脊线 | `"Suggestive Contours" DeCarlo "Apparent Ridges" Roberts Cross outline` |
| **2D 艺术介质后处理** | Kyprianidis et al.（*Anisotropic Kuwahara*）<br>*Sable* / *Spider-Verse* / *Arcane* 风格拆解 | 各向异性桑原水彩笔触、湿画法边缘颜料沉淀、45° 半调网点（Halftone）、交叉钢笔排线（Cross-Hatch） | `"Anisotropic Kuwahara" watercolor pigment edge darkening halftone cross hatching shader` |
| **游戏与资产预生成烘焙** | ***Dead Cells***（3D→2D 法线贴图烘焙）<br>Ryan Brucks（*Octahedral Impostors*）<br>VTracer / Marching Squares 矢量提取 | Albedo + Normal Map 序列图集（保留实时动态打光）、八面体 360° 伪体、Dual Contouring 转低模骨骼、3D 纹理 SDF 烘焙 | `"Dead Cells" 3D to 2D normal map baking OR "Octahedral Impostors" OR SDF 3D texture brick` |
