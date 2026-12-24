import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// 位置唯一律 & 零技术术语律：对模板静态扫描，防新页面把菜单大标题、英文术语、会计小注抄回来
function vueFiles(sub: string): string[] {
  const dir = join(process.cwd(), "src", sub);
  return readdirSync(dir)
    .filter((f) => f.endsWith(".vue"))
    .map((f) => join(dir, f));
}

function templateOf(file: string): string {
  const s = readFileSync(file, "utf-8");
  const m = s.match(/<template>([\s\S]*?)<\/template>/);
  return m ? m[1] : "";
}

const BANNED_IN_TEMPLATE = [/YYYY-MM-DD/, /\bCSV\b/, /UTF-8/, /API\s*key/i, /\bLLM\b/];

describe("界面文案与位置唯一硬规则", () => {
  const templates = [...vueFiles("views"), ...vueFiles("components")].map((f) => [f, templateOf(f)] as const);

  it("各业务页面正文不渲染菜单同名大标题或 h1（菜单与手机外壳已承担位置名）", () => {
    for (const f of vueFiles("views")) {
      const t = templateOf(f);
      expect(t, f).not.toMatch(/\bd-title\b/);
      expect(t, f).not.toMatch(/<h1[\s>]/);
    }
  });

  it("模板可见文本与 placeholder 不含 YYYY-MM-DD / CSV / UTF-8 / API key / LLM", () => {
    for (const [f, t] of templates) {
      for (const rx of BANNED_IN_TEMPLATE) {
        expect(rx.test(t), `${f} 命中 ${rx}`).toBe(false);
      }
    }
  });
});
