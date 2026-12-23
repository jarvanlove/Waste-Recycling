# direction-approved · 废品回收系统高保真原型

日期：2026-11-25

## 展示了哪几版
| 方向 | 文件 | 最终截图 |
|---|---|---|
| 方向一 · 留白信任（原研哉） | design-demos/dir-1.html | design-demos/polish/dir-1/round-5/桌面-01.png |
| 方向二 · 亲切金融（借 Monzo 机制） | design-demos/dir-2.html | design-demos/polish/dir-2/round-5/桌面-01.png |
| 方向三 · 色谱分类（借传统色卡机制） | design-demos/dir-3.html | design-demos/polish/dir-3/round-5/桌面-01.png |

备选未做：佐藤可士和巨字"收"、爱回收品类宫格、小红书双列卡片流。

## 用户选择的原话
> "dir-1.html 是我喜欢的，dir-3.html 也不错 dir-2.html 不行"

## 结论
- **选定：方向一 · 留白信任**——冷纸白 #FAFAF7 + 墨黑 + 松绿 #2F5D3A，细黑体标题，衬线只给价格数字，真实照片开场，打印价目单式价目表
- 方向三（色谱分类）用户也认可，其"品类色条/涨跌箭头"等元素可作为后续迭代的混搭素材
- 方向二（琥珀亲切金融）否决

## 定稿后要避开的
- 琥珀/橙色系满铺、粉彩圆角卡片、大圆角抽屉面板（方向二的表达层）

---

## 2026-12-23 · 3A 深度精修方向（本轮高保真稿依据）

用户在 0.21.0 收口时拍板：**保留 dir-1 留白信任的纸感基因，做深度精修**——重排层级、补齐圆角梯度、主色实心按钮与自绘图标、价格提回首屏；先出 1 套双端高保真设计稿给用户确认，满意后再改 UI 代码（用户明确批准前不动 `admin/src` 与 `miniprogram/` 视觉实现）。

- 精修稿：design-demos/polish-v1/mp.html（小程序 10 屏 · 375×812）、design-demos/polish-v1/admin.html（管理端桌面 12 屏 · 1440×900 + 手机 3 屏 · 390×844）；总览 `index.html`、对比 `compare.html`
- 状态：**已获用户正式批准（Approved Golden）**——2026-12-23 第 5 轮修稿后用户明确拍板「设计稿通过，开始刀 3」
- 圆角梯度 token：控件 R10 / 卡片 R14 / 重点卡与弹层 R20 / 聊天气泡 18px 且发送方一角 4px 不对称 / 打印件直角或 ≤4px / 主按钮松绿 165° 微梯度
- 铁律延续：禁第三方图标库（全手写内联 SVG）、禁原生控件外观、零随意新增 hex（松绿系内推导）、正文 ≥14px 标签 ≥12px


## 2026-12-23 · polish-v1 高保真终稿正式批准（Golden 生效）

用户在第 5 轮修稿（欠款账务自洽、首页补原生 tabBar、价目文案对齐与 5 项体验加分项，提交 `37aee11`）后明确拍板：

> 原话：「设计稿通过，开始刀 3」

- 正式 Approved Golden 路径：
  - 小程序：`design-demos/polish-v1/mp.html`（m1–m10，375×812）与终稿截图 `design-demos/polish-v1/shots/final/m1.png` … `m10.png`
  - 管理端：`design-demos/polish-v1/admin.html`（a1–a12 桌面 1440×900，am1–am3 手机 390×844）与 `shots/final/a*.png`、`am*.png`（供刀 4 / 刀 5 使用）
- 边界：保留项目 baseline `dir-1 留白信任`（`docs/design/UI_VISUAL_BASELINE.json` 不改，属 3A 深度精修而非另起方向）；自刀 3（0.23.0 小程序）起允许修改 `miniprogram/` 与后续获批刀次 `admin/src/` 视觉实现代码。
