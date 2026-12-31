# 刚体机械的 2D 正投影与无穿模 XY 旋转（L1-Rigid）

适用于折叠自行车、折叠梯、折臂灯、支架、机械结构等以管件与平板为主的交互式产品页。

## 1. 真实毫米坐标系 + 一函数多用

- 坐标约定：右手系 `X` 纵深、`Y` 宽度、`Z` 离地高度（`Z = 0` 为地面）；或侧视 2D 下 `x` 向前、`y` 向上（写 SVG 时取 `-y`）。
- 核心渲染器写成**纯函数** `render(state, palette)`，直接复用到：
  1. 首屏可交互舞台（绑定滑杆、播放按钮、实时尺寸标尺与“腾出空间”色块幕布）；
  2. 多步分解序列（CSS `flex` 权重严格等于对应 SVG `viewBox` 宽度，确保所有帧共享同一毫米比例尺）；
  3. 1:1 真实物品收纳对比（书桌、门缝、沙发底、行李箱，仅替换配色对象 `palette`）；
  4. 俯视/运动包络辅助图（补足侧视看不见的扫掠半径或轨迹弧）。

## 2. 双描边管件原语 `T()`

不手算管件外框多边形，每根结构管连续画两遍折线：

```js
const L = (pts, w, col, cap = 'round') =>
  `<path d="M${pts.map(p => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}" fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="${cap}" stroke-linejoin="round"/>`;
const T = (pts, w, col, cap = 'butt') => L(pts, w + 7, INK, cap) + L(pts, w - 3, col, cap);
```

无论投影如何压缩缩放，所有管件的外黑边宽度始终均匀锐利。

## 3. 两种 2D 空间旋转手法

### 手法 A：单轴绕竖轴折叠（《对半》自行车模式）
绕竖轴 `x = x_hinge` 旋转角度 `θ = a·π` 的侧视正投影：
- 任意点投影：`fx(x) = x_hinge + (x - x_hinge) * cos(θ)`，`y` 不变；
- 圆形车轮自动压成椭圆：`rx = r * |cos(θ)|, ry = r`；辐条 `x` 偏移乘 `cos(θ)`；
- 画家算法：先画折到背面的前半车 → 再画缩进立管内部的座管 → 再画前景后半车与铰链传动。

### 手法 B：整机 360° XY 平面旋转（双平行平面 BSP + 凸体背面剔除）
投影矩阵（绕中心 `cx` 在 XY 平面转 `ψ`，相机俯仰 `φ`）：
```js
const rx = (x - cx) * Math.cos(psi) - y * Math.sin(psi);
const ry = (x - cx) * Math.sin(psi) + y * Math.cos(psi); // +ry 指向观察者
const sx = rx;
const sy = -z * Math.cos(phi) + ry * Math.sin(phi);
const depth = ry * Math.cos(phi) + z * Math.sin(phi);
// 单位视线向量（用于六面体踏板背面剔除 dot(N, V) > 0）
const V = [Math.sin(psi) * Math.cos(phi), Math.cos(psi) * Math.cos(phi), Math.sin(phi)];
```
- `φ = 0°` 严格退化为纯水平正投影；`φ = 90°` 即同步 XY 俯视图。
- 对左右对称在 `Y = ±W/2` 的机械框架，用两张平行平面作精确 BSP：
  - `cos(ψ) >= 0` 时按 **`-Y 远架 → 内部踏板/横杆（按 depth 排序）→ +Y 近架`** 绘制；`cos(ψ) < 0` 反转；
  - 单侧架内按 `sin(ψ)` 正负决定前梁与后撑先后。
  - 全程不断管、零穿模、零跳变。

## 4. 刚体联动解析解（拒绝目测插值）

四连杆/中撑折锁一律用精确几何方程（如圆-圆求交解出踏板倾角 `γ`，`L_arm = span_open / 2` 解出 180° 死点中撑上折高度），在 JS 外先用 Python 脚本验证全角度无碰撞、误差 `< 1e-12 mm` 再固化参数。
