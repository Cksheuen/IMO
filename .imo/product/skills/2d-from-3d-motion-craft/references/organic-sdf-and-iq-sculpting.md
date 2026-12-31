# 有机曲面 SDF 雕刻与 2D 外轮廓提取（L1-Organic / L2-Scene）

提炼自 **Inigo Quilez**（*Happy Jumping* / *Selfie Girl* / `iquilezles.org`）、**John Muir Laws**（*The Laws Guide to Drawing Birds*）、**Michael Mattesi**（*FORCE: Animal Drawing*）与 **Gooch / Strothotte**（NPR）。

## 1. 生物造型先定流势与羽区，不拼几何积木

- **主动作线（Line of Action, Mattesi）**：头 → S 形颈 → 躯干 → 尾用连续曲线贯通，禁止在关节处切出孤立闭合黑圈。
- **羽区与翼型分组（Laws）**：鸟翼不是“两节直胶囊 + 粘毛刺”。拆成**弧形前缘覆羽盾（Coverts）+ 小翼羽（Alula）+ 扇形初级/次级飞羽刃（Primaries/Secondaries）**；收翅时自然贴合船形体侧，展翅时呈轻薄空气动力微拱（Camber）。

## 2. 核心 GLSL 雕刻原语（IQ Playbook）

```glsl
// 多项式光滑并集：消除颈/肩/躯干/腿袖之间的乐高接缝
float smin(float a, float b, float k) {
  float h = max(k - abs(a - b), 0.0) / k;
  return min(a, b) - h * h * h * k * (1.0 / 6.0);
}
float smax(float a, float b, float k) { return -smin(-a, -b, k); }

// 变径胶囊：返回 vec2(dist, h)，h∈[0,1] 用于平滑收细与局部着色
vec2 sdStick(vec3 p, vec3 a, vec3 b, float r1, float r2) {
  vec3 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
  return vec2(length(pa - ba * h) - mix(r1, r2, h*h*(3.0 - 2.0*h)), h);
}

// 梭形双弧旋转体：两头自然收尖、中间饱满（单片飞羽、闭合翼盖、宽扁鸟喙、冠羽首选！）
float sdVesicaSegment(vec3 p, vec3 a, vec3 b, float w) {
  vec3 c = 0.5 * (a + b);
  float l = length(b - a);
  vec3 v = (b - a) / max(l, 1e-5);
  float y = dot(p - c, v);
  vec2 q = vec2(length(p - c - y * v), abs(y));
  float r = 0.5 * l;
  float d = 0.5 * (r*r - w*w) / max(w, 1e-5);
  vec3 h = (r*q.x < d*(q.y - r)) ? vec3(0.0, r, 0.0) : vec3(-d, 0.0, d + w);
  return length(q - h.xy) - h.z;
}
```

### 负空间五官雕刻（避免“贴黑点”）
1. 用 `smax(dHead, -dSocket, 0.006)` 挖出浅眼窝；
2. 嵌入球体眼球，在眼球局部单位坐标 `ep = (p - eyeC) / r` 上解析划分 `眼白 / 追踪目标的瞳孔 / 白色高光点`；
3. 眼球外 `1.5 mm` 包一层球壳，按 `blink` 与 `smile` 旋转平面切出**可眨眼、可笑弯的 3D 上下眼睑**，再加独立细眉毛。

## 3. 3-Pass 管线打包与必避深坑

| Pass | 目标 FBO / 过滤 | 输出通道 | 关键坑点 |
| :--- | :--- | :--- | :--- |
| **Pass 1 (SDF)** | `rtGeo` (**必须 `gl.NEAREST`**) | `R`: 量化明暗 + 3 步 AO + 地面接触影<br>`G`: `matId / 255`<br>`B`: 紧凑线性深度 `[0..1]`<br>`A`: 机械面法线量化 | 包围盒早退**必须返回 `dBound`**（禁止 `1e5`）；非均匀缩放后距离乘 `min(sx,sy,sz)` 维持 Lipschitz ≤ 1 |
| **Pass 2 (Base 2D)** | `rtCol` (`gl.LINEAR`) | `RGB`: 纯净 2D 填色（先不叠墨线）<br>`A`: 亚像素平滑墨线遮罩 | **精细五官材质不加外扩粗黑边**；胸羽/喙脊等柔过渡材质对豁免黑线；法线折棱只对硬质机械开启 |
| **Pass 3 (Media)** | 屏幕输出 | 最终 2D 艺术介质成品 | 先对 `RGB` 做水彩/网点/排线处理，最后再叠 `A` 通道墨线，墨线绝不被滤波糊掉 |

## 4. 3 步解析 SDF AO（低成本 2D 接触影）

```glsl
float calcAO(vec3 pos, vec3 nor) {
  float occ = 0.0, sca = 1.0;
  for (int i = 0; i < 3; i++) {
    float h = 0.018 + 0.042 * float(i);
    occ += (h - mapScene(pos + h * nor).x) * sca;
    sca *= 0.65;
  }
  return clamp(1.0 - 2.4 * occ, 0.0, 1.0);
}
```
将其用 `smoothstep(0.38, 0.78, ao)` 量化为干净的 2D 接触暗面，既保持 2D 平涂风，又让脚踩踏板、喉囊下、翼根处立刻有扎实空间接触感。
