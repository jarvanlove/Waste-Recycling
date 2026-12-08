---
title: Product UI Contract
status: draft
updated: 2026-12-02
---

# Product UI Contract

## Design Authority

Visual sources are authoritative in this order:

1. Approved Golden Screens or approved Figma nodes.
2. Product goals, user tasks, real content, and accessibility needs.
3. Project design tokens, product components, and interaction patterns.
4. Approved Design RFCs and decisions.
5. Project UI Skill Registry.
6. Generic or third-party UI Skills, library defaults, and model preferences.

Lower-priority sources must not override higher-priority sources.

## Project Facts

- Design Authority owner: 用户本人（三方向盲选记录见 design-demos/direction-approved.md）
- Approved Figma sources: 无（高保真原型替代：design-demos/dir-1.src.html / dir-1-admin.src.html）
- Approved Stitch directions: 无；已批准方向 = dir-1 留白信任
- Component entrypoint: admin/src/App.vue + Element Plus
- Token source: admin/src/styles/tokens.css
- Browser verification command: Playwright 截图（docs/design/qa/<task-id>/）
- Screenshot location: docs/design/qa/
- Accessibility verification command: 对比度人工核对 + Playwright 快照
- 库存模块（admin /inventory）无高保真原型（dir-1-admin 五模块不含库存），2026-12-08 用户裁定为有意差异；视觉由 dir-1 留白信任语言 + LedgerView 既有版式块推导（inventory-u1，对照源记录于 qa/inventory/visual-qa.md）

## Visual Direction Baseline

- Project baseline: `docs/design/UI_VISUAL_BASELINE.json`
- Shared direction registry: `<runtime-root>/00_system/registry/ui_visual_directions.json`
- Direction selection: dir-1 留白信任（见 UI_VISUAL_BASELINE.json）

When no approved screen, Figma node, or existing project baseline exists, use the registry fallback direction. Do not randomize colors. The registry contains six production-safe defaults, controlled directions that require an explicit user choice, and reference-only palettes that cannot become a production baseline.

The first approved U1+ direction becomes the project baseline. U1 and U2 work must retain it. A different direction requires a U3 task, an approved Design RFC, and an updated project baseline. Implement semantic tokens such as canvas, surface, text, border, action, accent, and focus state; do not add ad hoc hex values from a color chart.

## Implementation Boundaries

- Reuse approved project components and tokens before adding a new visual value.
- Do not change information architecture or visual direction during implementation.
- Do not install a UI library, icon set, font, or visual baseline without an approved Design RFC.
- Do not update a Golden Screen or screenshot baseline without explicit approval.
- Do not use a controlled visual direction without recording the user's selection note on the UI task.
- A named third-party UI Skill may propose or execute only the role recorded in `UI_SKILL_REGISTRY.yaml`.

## Required States

When relevant, cover default, hover, active, focus-visible, disabled, loading, empty, error, success, permission, long-content, and responsive states.

## Evidence

Material UI work needs fixed-viewport browser screenshots, a Visual QA report, accessibility evidence, and explicit Design Authority approval before release.
