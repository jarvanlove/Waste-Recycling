import sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent

TARGETS = {
    "mp.html": ["m1","m2","m3","m4","m5","m6","m7","m8","m9","m10"],
    "admin.html": ["a1","a2","a3","a4","a5","a5m","a6","a7","a8","a9","a10","a11","am1","am2","am3"],
}

def size_of(pid):
    if pid.startswith("m") and not pid.startswith("am"):
        return (375, 812)
    if pid.startswith("am"):
        return (390, 844)
    return (1440, 900)

def run(pages_filter=None, tag="r1"):
    out_dir = BASE / "shots" / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    report = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for page_name, ids in TARGETS.items():
            for pid in ids:
                if pages_filter and pid not in pages_filter:
                    continue
                w, h = size_of(pid)
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                page.goto(f"{(BASE / page_name).as_uri()}?only={pid}")
                page.wait_for_function("window.__READY === true", timeout=15000)
                page.wait_for_timeout(120)
                el = page.locator(f"#{pid}")
                el.screenshot(path=str(out_dir / f"{pid}.png"))
                info = page.evaluate("""(pid) => {
                    const root = document.getElementById(pid);
                    const issues = [];
                    const cls = ['.p-scroll', '.d-content', '.mob-body'];
                    for (const sel of cls) {
                        root.querySelectorAll(sel).forEach((n, i) => {
                            if (n.scrollHeight > n.clientHeight + 2) issues.push(`${sel}[${i}] vertical overflow ${n.scrollHeight}>${n.clientHeight}`);
                            if (n.scrollWidth > n.clientWidth + 1) issues.push(`${sel}[${i}] horizontal overflow ${n.scrollWidth}>${n.clientWidth}`);
                        });
                    }
                    root.querySelectorAll('*').forEach(n => {
                        if (n.children.length === 0 && n.textContent.trim()) {
                            const r = n.getBoundingClientRect();
                            const pr = root.getBoundingClientRect();
                            if (r.right > pr.right + 1 || r.left < pr.left - 1) issues.push('text outside root: ' + n.textContent.trim().slice(0,20));
                        }
                    });
                    return {w: root.offsetWidth, h: root.offsetHeight, issues};
                }""", pid)
                report.append({"id": pid, **info})
                page.close()
        browser.close()
    print(json.dumps(report, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    tag = sys.argv[1] if len(sys.argv) > 1 else "r1"
    pf = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    run(pf, tag)
