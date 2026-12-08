# Visual QA Report: settings-u1

## Verdict

- Task: 设置页：品类管理（dir-1-admin 模块五原型）+ 站点信息表单
- Release: Pass with approved exceptions（三项原型偏差 2026-12-08 用户裁定，登记 UI_CONTRACT Project Facts）
- Reviewed viewports and states: 1440×900 真数据态（Playwright 全页截图，impl-settings.png）；加载/空/错误态由 vitest mock 断言覆盖；弹窗交互（编辑/添加/删除确认）由 vitest 断言 + 截图后人工点开核对

## 对照原型（proto-settings.png，dir-1-admin.html 模块五可交互原型）

一致项：
- 模块头：标题「设置」+ 右侧 note + 下单墨线（原型 note 为「示例数据」，impl 为「站点信息与品类维护」，语义化替换）
- sectionHead「品类管理」：12px ink-soft 0.25em 字距 + 底部墨线
- 大类组头 catRow（ink-soft 0.25em）+ 叶子行 tr（min-height 56、hairline-soft 细分隔、名称 flex:2）
- modeTag：26px 高、hairline 边框、3px 圆角、「按重|按件」文案（原型 it.unit 判断口径一致）
- 操作列 96px 右对齐 + 44px 高墨线「编辑」按钮（原型唯一操作）
- 「添加品类」48px 高墨线按钮（letter-spacing 0.2em）
- 弹窗：modal-overlay 32% 墨透明 + 纸白底墨线框 R2 + 墨绿实底主按钮 + 墨线次按钮 + 手写 radio（14px 圆点/松绿选中内点）

登记偏差（用户裁定，非缺陷）：
1. 品类行与编辑/添加弹窗不含单价字段——定价归价目表模块（PricesView），设置页只管品类结构
2. 原型「站长账号」（账号名 + 修改密码）改造为站点信息表单（站名/营业时间/地址/电话四行下划线输入 + 墨绿实底保存 + 绿色 hint）——V1 不做密码管理
3. 操作列新增「删除」按钮（原型无删除）：无引用（has_refs=false 且子品类=0）才可点，被引用置灰 0.5 透明度 + title 原因；大类组头带 mini 编辑/删除（原型组头无操作）

## P0

- None

## P1

- None

## P2

- impl 截图含历次 verify 验收遗留的「验收<时间戳>」测试品类（开发库真实状态，非页面缺陷）；生产使用不受验证脚本影响（唯一标记品类，可手动删除）
- 390px 视口不保证（桌面站长端，既有惯例）

## Evidence Reviewed

- Approved design sources: design-demos/dir-1-admin.html（模块五可交互原型）
- Browser screenshots: qa/settings/impl-settings.png（实现）+ qa/settings/proto-settings.png（原型，Playwright 点导航截取）
- Accessibility evidence: qa/settings/accessibility.md

## Required Follow-up

- 无
