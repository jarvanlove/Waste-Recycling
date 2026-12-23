# Visual QA Report: settings-llm-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 移除「119 元 token 套餐」等不实商业文案（实测页面含「119」=`False`），模型输入 placeholder 简洁说明、标签不折行。
- 引擎选择改自绘 radio、启用开关开启态用松绿主色 `var(--pine)`，「刷新可选模型」与「保存引擎配置」主次分明且高度对齐。
- 保存反馈改页面内自绘 `.settings-notice` 状态条（去 `ElMessage`），与设置页整体视觉一致。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| settings_llm | 1440 | 1440 | 0 | 0 |

## 打磨环
1. 修前开关用默认蓝色/第三方样式突兀、提示用 `ElMessage` 跳脱纸感风格；统一松绿与内联状态条后重拍确认。
