# Visual QA Report: settings-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 区块顺序调整为「站点信息 → 品类管理 → 问一问引擎」，顶部提供自绘锚点按钮平滑滚动直达；实测 `siteY=146.5 < catY=527`。
- 「混装暂存」系统内置品类显示「系统内置」徽标，不再出现编辑/删除按钮（实测该行按钮列表 `[]`）；后端同步返回 `is_system` 且接口层 422 保护。
- 品类大类行浅底圆角加粗与子品类缩进层级分明；删除按钮改红描边（不再像浅粉禁用态），禁用态也不降透明度。
- 站点输入框改实线边框清晰可辨；顶部 header 与三区块统一 `.d-card` 卡片风；彻底移除第三方 `ElMessage` 改自绘 `.settings-notice`（带 × 关闭与成功/警告/错误三态）；页面无「119」字样（实测 `has119=False`）。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| settings_top | 1440 | 1440 | 0 | 0 |
| settings_cat | 1440 | 1440 | 0 | 0 |
| settings_mob | 390 | 390 | 0 | 0 |

## 打磨环
1. 修前品类大类与子行视觉同权、删除钮浅粉像不可点、系统内置「混装暂存」仍能误点删除；按 `is_system` 标记+层级底色重排后重拍确认。
