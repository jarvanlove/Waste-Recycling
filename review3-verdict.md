# 0.12.0 对抗审查合成判定（codex ×3：skeptic / architect / minimalist，rc=0 无超时）

## Intent

下单页选品链路由 category_name 键改 category_id 键（0.9.0 接受项回填），同名品类不串、脏 storage 丢弃、预填按 id 命中，服务端零改动。

## Verdict: PASS（无 high；4 项 medium 共识必修 + 3 项 low 接受，4 项驳回登记）

## Findings（去重按严重度）

1. **[medium] applyPrefill 畸形 id 注入** — `priceMap["constructor"]` 继承属性命中 → NaN 总额/无 category_id 提交项；`[99]` 数组强转键选中真实行；`"2kg"` parseFloat 前缀通过按件校验。S2/A1。修复：id 须有限正整数 + hasOwnProperty 查目录 + quantity 有限正数校验。
2. **[medium] verify card 断言不精确** — `isinstance(True, int)` 为真（bool 是 int 子类，可配 id=1 蒙混）+ membership 任意在价 id 都过（纸板 id 替旧空调也绿）。S3/A3/M2。修复：`type() is int` 排除 bool + 精确比对该请求品类在价目中的 id；命令替换传参去掉共享 /tmp 文件。
3. **[medium] 页面测试不锚 wxml 绑定** — 测试直注 dataset.id，wxml 回退 data-name 时真机写 `_picked.undefined` 而测试仍绿。S4/A3。修复：check-structure.mjs 加 sell.wxml 静态锚（有 data-id、无残留 data-name）。
4. **[medium] 历史价目测试可被绕过** — 跨天修复「回找空闲日期」有洞：昨天已占用时 fixture 被挪更远，router `_latest_price_list` 选中昨天（最近历史）更新 0 行，guard 移除仍假绿。S5/A7/M1。修复：fixture 品类挂到 router 实际选中的历史 list。
5. **[low] 脏 storage 应读完即删** — 无 id 的 name-only 草稿保留在 storage，与 CHANGELOG「丢弃」矛盾，代码回滚后会复活误消费。S1/M3。修复：onLoad 见 sell_prefill 即 removeStorageSync，只消费带合法 id 的。
6. **[low] movers 同名 wx:key 重复** — topMovers 输出按名展示、wxml wx:key="category_name"，同名双品类同涨跌时 key 冲突。S7。修复：输出带 category_id，wx:key 改 id。
7. **[low] /tmp/verify-card-id.txt 共享文件** — set -e 失败跳过清理 + 并发互踩。S8。修复：命令替换直接传参。

## 驳回（登记不修）

- **第二次预填 onShow 不消费**（A4）：0.5.0 起既有行为（storage 读在 onLoad），本切片未承诺；同 id 合并检测沿用 key-count 差值亦既有语义。登记后续。
- **数字键枚举序副作用**（A6/M6）：JS 对象整数键按数值枚举，items 顺序与插入序不同——服务端按 id 校验、金额求和与序无关，无业务依赖；CHANGELOG 记载。
- **测试瘦身/注释重复/dead unit**（M4/M5/M7）：打磨项；`unit` 为 name 键时代既有字段，非本切片孤儿。

## What Went Well

- 同名双「纸板」夹具 + 脏 storage + 价目外 id + dataset 链路四组用例获三镜头认可；architect 实测 `99`/`"99"` 同键、buildItems 保留数值类型，id 模型自洽。
- 422 保留的论证（展示一致性/seed upsert/问一问 containment）三镜头无异议。

## Lead Judgment

全 medium（1-4）accept；low（5-7）accept；驳回 3 类注明理由。修复后回归 mjs 全套 + pytest + vitest + verify-orders.sh，CHANGELOG 补修复轮与排序副作用记载。
