# Visual QA Report: settings-llm-u1（0.24.0 问一问引擎区块精修）

## Verdict
- Release: **Pass**
- Reviewed viewports: 1440×900 与 390×844（390 下引擎区块位于设置页底部，随整页 `flex-wrap` 适配，手机设置整页 `scrollWidth=390`）。

## 0.24.0 计划逐项对照
| 计划要求 | 落地结果 | 证据 |
|---|---|---|
| 主/备模型 placeholder 改「默认（自动选择）」，下方放说明 | 两个输入框 placeholder 均为 `默认（自动选择）`；主模型下方说明「留空则由服务端按供应商自动选择当前默认模型」，备用模型下方「主用模型超时或不可达时自动切换到备用模型」 | `s3-settings-llm.png` |
| 「自动跟随最新」加宽不换行 | 标签加 `nowrap` 固定宽度不折行，右侧自绘 switch 与说明文字（「每次问答前从官方接口取最新模型（token 套餐慎开）」） | `s3-settings-llm.png` |
| 「刷新可选模型」与「保存引擎配置」同高 44px、主次分明 | 第一轮实拍发现 `.mini-btn`（26px）因后写覆盖了高度，已改为 `.mini-btn.llm-refresh-btn` 提高优先级固定 `height: 44px` 白底描边次按钮；保存按钮 `.btn-save` 44px 松绿渐变主按钮 | 第二轮实拍 `s3-settings-llm.png` 两按钮等高对齐 |
| 供应商 radio 与自绘开关 | MiniMax 主用 / DeepSeek 主用 / 关闭 LLM（纯规则）均为自绘圆点 radio；自动跟随最新为自绘 switch，无原生 radio/select 外观 | `s3-settings-llm.png` |

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- Approved design sources: `design-demos/polish-v1/admin.html`, `design-demos/polish-v1/shared.css`
- Browser screenshots:
  - `docs/design/qa/settings-llm-u1/s3-settings-llm.png`

## Required Follow-up
- 无
