# Interaction chain test for dir-1.html — scoped queries (phone vs desk), exits non-zero on failure.
import sys
from playwright.sync_api import sync_playwright

URL = r'file:///C:/Work/note/CursorWorkSpace/Waste-Recycling/design-demos/dir-1.html'
errors = []

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1600, 'height': 1000})
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(URL)
    pg.wait_for_timeout(2500)

    phone = pg.locator('[data-mp-scroll]')
    phone_footer = pg.locator('[data-mp-footer]')
    tabbar = pg.locator('[data-mp-tabbar]')
    desk = pg.locator('#deskScope')

    def check(name, cond):
        print(('PASS' if cond else 'FAIL'), name)
        if not cond:
            errors.append('check failed: ' + name)

    # 1. mp: category tab switch
    phone.get_by_text('家电', exact=True).first.click()
    pg.wait_for_timeout(300)
    check('mp: jiadian tab shows old AC', phone.get_by_text('旧空调', exact=True).is_visible())
    check('mp: jiadian tab hides newspaper', phone.get_by_text('报纸', exact=True).count() == 0)
    phone.get_by_text('全部', exact=True).click()
    pg.wait_for_timeout(300)
    check('mp: all restores newspaper', phone.get_by_text('报纸', exact=True).is_visible())

    # 2. mp: order buttons + agent entry
    phone_footer.get_by_text('上门收', exact=True).click()
    pg.wait_for_timeout(200)
    check('mp: pickup feedback', phone_footer.get_by_text('师傅会在今天联系你', exact=False).is_visible())
    phone_footer.get_by_text('问一问', exact=False).click()
    pg.wait_for_timeout(200)
    check('mp: ask feedback', phone_footer.get_by_text('AI 告诉你大概值多少', exact=False).is_visible())

    # 3. mp: tabBar switch
    tabbar.get_by_text('订单', exact=True).click()
    pg.wait_for_timeout(200)
    check('mp: orders placeholder', phone.get_by_text('你的回收订单会列在这里', exact=False).is_visible())
    tabbar.get_by_text('首页', exact=True).click()
    pg.wait_for_timeout(200)

    # 4. desk: pick category -> weight -> amount
    desk.get_by_text('废铁', exact=True).click()
    pg.wait_for_timeout(200)
    desk.locator('input[type=number]').first.fill('12.5')
    pg.wait_for_timeout(300)
    check('desk: line amount 12.5x1.8=22.50', desk.get_by_text('¥ 22.50', exact=True).is_visible())

    # 5. add line -> total
    desk.get_by_text('加入明细', exact=True).click()
    pg.wait_for_timeout(200)
    check('desk: bill line added', desk.get_by_text('12.5kg × ¥1.80', exact=True).is_visible())

    # 6. edit unit price
    desk.locator('input[type=number]').nth(1).fill('2.0')
    pg.wait_for_timeout(200)
    desk.locator('input[type=number]').first.fill('10')
    pg.wait_for_timeout(300)
    check('desk: repriced 10x2.0=20.00', desk.get_by_text('¥ 20.00', exact=True).first.is_visible())

    # 7. add second line -> delete first line
    desk.get_by_text('加入明细', exact=True).click()
    pg.wait_for_timeout(200)
    desk.locator('span[title="删除此行"]').first.click()
    pg.wait_for_timeout(200)
    check('desk: after delete total 20.00', desk.get_by_text('¥ 20.00', exact=True).first.is_visible())

    # 8. piece-priced category
    desk.get_by_text('旧空调', exact=True).click()
    pg.wait_for_timeout(200)
    check('desk: piece unit shown', desk.get_by_text('按件计', exact=False).is_visible())

    # 9. confirm payment -> paid state -> summary
    desk.get_by_text('确认收款', exact=True).click()
    pg.wait_for_timeout(300)
    check('desk: paid state', desk.get_by_text('已入账', exact=True).is_visible())
    check('desk: summary count 3', desk.get_by_text('3', exact=True).is_visible())
    check('desk: summary paid 133.60', desk.get_by_text('¥ 133.60', exact=True).is_visible())

    # 10. new order
    desk.get_by_text('再开一单', exact=True).click()
    pg.wait_for_timeout(200)
    check('desk: new order resets bill', desk.get_by_text('还没有明细', exact=False).is_visible())

    b.close()

js_errors = [e for e in errors if not e.startswith('check failed')]
print('\nJS/console errors:', js_errors if js_errors else 'none')
sys.exit(1 if errors else 0)
