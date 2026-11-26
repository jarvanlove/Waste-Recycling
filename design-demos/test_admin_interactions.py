# 精修复测：dir-1-admin.html 五模块全链路（独立 Playwright 实例，测完即关）
import sys
from playwright.sync_api import sync_playwright

URL = r'file:///C:/Work/note/CursorWorkSpace/Waste-Recycling/design-demos/dir-1-admin.html'
SHOT = r'C:/Work/note/CursorWorkSpace/Waste-Recycling/design-demos/polish/dir-1-admin'
errors = []

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1600, 'height': 1100})
    pg.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
    pg.goto(URL, wait_until='domcontentloaded', timeout=90000)
    pg.wait_for_timeout(5000)

    def check(name, cond):
        print(('PASS' if cond else 'FAIL'), name)
        if not cond:
            errors.append('check failed: ' + name)

    # ---- 0. 圆角规范（R1 按钮 3px / R2 弹窗 6px / R3 徽记 999px / 卡片纸张 R0） ----
    r1 = pg.evaluate("() => getComputedStyle(document.querySelector('button.mi-btn-green')).borderTopLeftRadius")
    check('radius: R1 button 3px', r1 == '3px')
    card_r = pg.evaluate("""() => {
      const el = [...document.querySelectorAll('div')].find(d => d.textContent === '黄板纸（纸皮）约 15kg');
      return getComputedStyle(el.parentElement).borderRadius;
    }""")
    check('radius: order card R0 square', card_r == '0px')
    pg.get_by_text('价目表', exact=True).first.click()
    pg.wait_for_timeout(400)
    badge_r = pg.evaluate("""() => {
      const el = [...document.querySelectorAll('span')].find(s => s.textContent === '示例价目');
      return getComputedStyle(el).borderTopLeftRadius;
    }""")
    check('radius: masthead badge capsule 999px', badge_r == '999px')
    pg.locator('button', has_text='调价').first.click()
    pg.wait_for_timeout(400)
    modal_r = pg.evaluate("""() => {
      const el = [...document.querySelectorAll('div')].find(d => getComputedStyle(d).position === 'fixed' && d.textContent.includes('确认调价'));
      return getComputedStyle(el.firstElementChild).borderRadius;
    }""")
    check('radius: modal R2 6px', modal_r == '6px')
    pg.mouse.click(5, 5)   # 点遮罩关闭弹层
    pg.wait_for_timeout(300)
    pg.get_by_text('订单看板', exact=True).first.click()
    pg.wait_for_timeout(400)

    # ---- 1. 导航五模块切换 ----
    for label, marker in [('称重结算台', '称重结算台'), ('价目表', '今日价目'), ('流水账', '本周收支'), ('设置', '品类管理'), ('订单看板', '订单看板')]:
        pg.get_by_text(label, exact=True).first.click()
        pg.wait_for_timeout(500)
        check('nav -> ' + label, pg.get_by_text(marker, exact=True).first.is_visible())
    pg.screenshot(path=SHOT + '/admin-orders.png')

    # ---- 2. 看板：接单 / 完成 / 改时间 / 取消 ----
    pg.get_by_text('接单', exact=True).first.click()
    pg.wait_for_timeout(400)
    check('board: accept moves card to 已接单', pg.get_by_text('预约 今天下午', exact=False).first.is_visible())
    pg.get_by_text('完成', exact=True).first.click()
    pg.wait_for_timeout(400)
    check('board: done card shows 实付', pg.get_by_text('实付 ¥ 18.00', exact=True).is_visible())
    check('board: overview paid updated 261->279', pg.get_by_text('¥ 279.00', exact=True).is_visible())
    pg.get_by_text('改时间', exact=True).first.click()
    pg.wait_for_timeout(300)
    check('board: reslot cycles slot', pg.get_by_text('预约 今天晚上', exact=True).is_visible())
    # 取消 o3（杂塑卡上的取消按钮）
    pg.get_by_text('杂塑 + PET 瓶约 8kg', exact=True).locator('xpath=ancestor::div[1]').get_by_text('取消', exact=True).click()
    pg.wait_for_timeout(300)
    check('board: cancel removes pending card', pg.get_by_text('杂塑 + PET 瓶约 8kg', exact=True).count() == 0)

    # ---- 3. 结算台：称重 -> 明细 -> 收款（含入账中加载态与已入账成功态） ----
    pg.get_by_text('称重结算台', exact=True).first.click()
    pg.wait_for_timeout(300)
    desk = pg.locator('div').filter(has_text='本行金额').last
    pg.get_by_text('废铁', exact=True).first.click()
    pg.locator('input[type=number]').first.fill('12.5')
    pg.wait_for_timeout(350)
    check('desk: line amount 22.50', pg.get_by_text('¥ 22.50', exact=True).first.is_visible())
    pg.get_by_text('加入明细', exact=True).click()
    pg.wait_for_timeout(250)
    pg.get_by_text('旧空调', exact=True).first.click()
    pg.locator('input[type=number]').first.fill('1')
    pg.wait_for_timeout(250)
    pg.get_by_text('加入明细', exact=True).click()
    pg.wait_for_timeout(250)
    check('desk: two bill lines', pg.get_by_text('12.5kg × ¥1.80', exact=True).is_visible() and pg.get_by_text('1台 × ¥150', exact=True).is_visible())
    check('desk: total 172.50', pg.get_by_text('¥ 172.50', exact=True).is_visible())
    pg.get_by_text('确认收款', exact=True).click()
    pg.wait_for_timeout(250)
    check('desk: paying state with progress', pg.get_by_text('入账中…', exact=True).is_visible())
    pg.wait_for_timeout(1100)
    check('desk: paid receipt no', pg.get_by_text('QS20261125-004', exact=False).is_visible())
    check('desk: paid amount flash-settled', pg.get_by_text('¥ 172.50', exact=True).is_visible())
    check('desk: today summary 4 单', pg.get_by_text('已收 4 单', exact=False).is_visible())
    pg.screenshot(path=SHOT + '/admin-desk-paid.png')
    pg.get_by_text('再开一单', exact=True).click()
    pg.wait_for_timeout(300)
    check('desk: reset for next order', pg.get_by_text('还没有明细', exact=False).is_visible())

    # ---- 4. 价目：调价弹层 / 记录 / 发布 ----
    pg.get_by_text('价目表', exact=True).first.click()
    pg.wait_for_timeout(300)
    check('prices: masthead', pg.get_by_text('今日价目', exact=True).is_visible() and pg.get_by_text('示例价目', exact=True).is_visible())
    check('prices: handwritten note', pg.get_by_text('今日纸皮涨了 2 分', exact=False).is_visible())
    pg.locator('button', has_text='调价').first.click()
    pg.wait_for_timeout(300)
    pg.locator('input[type=number]:visible').first.fill('1.30')
    pg.get_by_text('确认调价', exact=True).click()
    pg.wait_for_timeout(350)
    check('prices: new price in table', pg.get_by_text('¥1.30', exact=True).is_visible())
    check('prices: delta updated', pg.get_by_text('▲ +0.10', exact=True).first.is_visible())
    check('prices: record appended', pg.get_by_text('刚刚', exact=True).is_visible())
    pg.get_by_text('发布今日价目', exact=True).click()
    pg.wait_for_timeout(250)
    check('prices: published state', pg.get_by_text('已发布', exact=True).first.is_visible())
    pg.screenshot(path=SHOT + '/admin-prices.png')

    # ---- 5. 流水账：进入触发柱条入场 ----
    pg.get_by_text('流水账', exact=True).first.click()
    pg.wait_for_timeout(1000)
    check('ledger: summary cells', pg.get_by_text('¥ 1,850.00', exact=True).is_visible())
    check('ledger: chart bars grown', pg.evaluate("""() => {
      const gs = document.querySelectorAll('svg g[style*="scaleY"]');
      return gs.length === 7 && [...gs].every(g => g.style.transform === 'scaleY(1)');
    }"""))
    pg.screenshot(path=SHOT + '/admin-ledger.png')

    # ---- 6. 设置：添加品类（book 同源联动）/ 修改密码 ----
    pg.get_by_text('设置', exact=True).first.click()
    pg.wait_for_timeout(300)
    pg.get_by_text('添加品类', exact=True).click()
    pg.wait_for_timeout(300)
    pg.get_by_placeholder('如：不锈钢').fill('不锈钢')
    pg.get_by_placeholder('0.00').fill('3.50')
    pg.get_by_text('添加', exact=True).click()
    pg.wait_for_timeout(350)
    check('settings: new item row', pg.get_by_text('不锈钢', exact=True).last.is_visible())
    pg.get_by_text('价目表', exact=True).first.click()
    pg.wait_for_timeout(300)
    check('settings: book propagates to prices', pg.get_by_text('不锈钢', exact=True).nth(1).is_visible())
    pg.get_by_text('设置', exact=True).first.click()
    pg.wait_for_timeout(300)
    pg.locator('button', has_text='修改密码').click()
    pg.wait_for_timeout(300)
    pg.get_by_text('确认修改', exact=True).click()
    pg.wait_for_timeout(300)
    check('settings: pwd hint', pg.get_by_text('密码已更新（示例）', exact=True).is_visible())
    pg.screenshot(path=SHOT + '/admin-settings.png')

    b.close()

real = [e for e in errors if 'favicon' not in e.lower()]
print('---')
print('console/page errors:', len(real))
for e in real[:10]:
    print(' ', e)
sys.exit(1 if real else 0)
