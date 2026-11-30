# AGENTS.md

## Project Scope

This repository is a skills collection. Keep user-facing documentation aligned with the actual `skills/` directory and each skill's `SKILL.md`.

## Key Rules

- Use `rg` / `rg --files` for repository search.
- Do not treat `amz-market-depth-report`, `amz-lifecycle-strategy-report`, or `amz-demand-gap-report` as top-level skills. They are internal modules under `skills/amz-market-research-orchestrated/child_skills/`.
- `amz-market-research-orchestrated` is the only external trigger for the Amazon market research workflow.
- `amz-ad-architecture` is a top-level installable skill for Chinese Amazon advertising structures, cost-profit and CPC linkage, metric definitions, negative targeting, and seven-day optimization rules.
- `amz-create-image` is a top-level installable skill whose default designer handoff is a compact two-sheet workbook (`主图副图` and `A+需求`), including Premium A+ function and scene carousel planning when appropriate.
- The root README is for human users. Keep it concise and aligned with the actual installable skill directories.
- There is no root `docs/` directory currently. Sync project knowledge through `README.md`, this file, and skill-local `SKILL.md` / `references/`.
- Ignore untracked scratch or generated output directories unless the user explicitly asks to publish them.

- `cyber-motuo-content-pipeline` is the top-level installable orchestrator; its ten modules under `child_skills/` are internal workflow modules, not sibling top-level Skills.
- `skills/aihot/` is the vendored upstream AIHOT Skill. Preserve its MIT LICENSE and upstream instructions; AIHOT service/data and third-party content have separate usage terms.
- `skills/khazix-writer/` is a mandatory writing dependency for the WeChat pipeline. Before G4, read SKILL.md plus references/content_methodology.md and references/style_examples.md. If any cannot be read, block writing; never fall back to generic copywriting.
- `child_skills/topic-selection/` implements HKR (Happy/Knowledge/Resonance), six-dimension scoring, five article archetypes, long-form feasibility, 5–8 headline variants, and autonomous topic selection.
- Standard Khazix Writer long-form target is 4,000–8,000 Chinese characters. Do not pad short news; change topic or record an explicit short-form exception.
- `child_skills/visual-packaging/` follows 08 V2.0: narrative-beat-based visuals, 15–22 body visual positions for standard long-form, 2–4 GIF target with at least one genuine playable GIF, seven-step workflow, rights tracking, and complete asset manifest.
- `child_skills/wechat-layout/` is the 09 renderer and validator. It must preserve short paragraphs, standalone lines and continuous narrative; no structural headings by default. Run renderer and validator after 08 and before wechat-draft.
- The 09 production gate validates Khazix Writer load proof, L1–L4 pass, declared/actual word count, heading exceptions, asset mapping, and 08 visual plan. Demo fixtures are never production-ready.
- `wechat-draft` only saves a user-confirmed draft through an authorized channel; it does not rewrite the article and never publishes automatically.

## Validation

For the WeChat pipeline:

```bash
python -m unittest discover -s skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts -p "test_*.py" -v
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/render_wechat_article.py --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json --manifest skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/asset-manifest.example.json --out-dir output/wechat-demo
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/validate_wechat_layout.py --html output/wechat-demo/preview.mobile.html --manifest output/wechat-demo/asset-manifest.json --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json
```

The example is a demo fixture, not a production article. It must report `writer_gate_passed=false` and `wechat_ready=false`.


For `amz-market-research-orchestrated`, common checks are:

```bash
python -m unittest discover -s skills/amz-market-research-orchestrated/scripts -p "test_*.py" -v
npm run test:amz-browser
python skills/amz-market-research-orchestrated/scripts/validate_market_research_deliverables.py --dir reports/<report_dir>
python skills/amz-market-research-orchestrated/scripts/run_visual_parity_audit.py --dir reports/<report_dir>
python skills/amz-market-research-orchestrated/scripts/run_acceptance_proof.py --dir reports/<report_dir> --depth standard
python skills/amz-market-research-orchestrated/scripts/run_acceptance_proof.py --dir reports/<report_dir> --depth deep --reference-visual --download-root C:\Users\wz\Downloads\downloadpage
```

Acceptance semantics:

- Full acceptance requires `overall_pass=true`, `delivery_mode=full_acceptance`, and `full_acceptance_pass=true`.
- Real reports with insufficient data gates may be valid diagnostic deliveries only when `overall_pass=false`, `delivery_mode=diagnostic_delivery`, and `diagnostic_delivery_pass=true`; do not describe these as complete market conclusions.
- Visual audits may ignore remote image 400/403/404 resource failures, but JavaScript errors, page errors, missing required components, and layout overflow are still failures.

<!-- CODEX-OBSIDIAN-PROTOCOL:START -->
## Obsidian 项目记忆

- `project_id`: `shcsca-skills`
- 项目知识库入口：`C:\Users\wz\Documents\Obsidian Vault\20_Projects\shcsca-skills\项目主页.md`
- 默认不自动检索 Vault。只有用户明确要求查知识库、历史记录或过往决策时，才运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\wz\Documents\Codex\obsidian-memory-system\scripts\get-context.ps1" -Project shcsca-skills`；普通任务不得自动运行。
- Vault 默认只读；只有用户明确要求整理或更新笔记时才允许写入。
- 本文件的 full acceptance / diagnostic delivery 边界优先；事实状态以当前 Git、代码、运行、测试和交付证据为准。Vault 是历史上下文和可重建投影，冲突时标记旧笔记可能过期。
- 自动更新只能替换一对 `CODEX-KB-CURATOR` marker 之间的内容；marker 缺失、重复、嵌套或失衡时停止并报告。
- 不得修改 marker 外的人工内容，不得写入密钥、令牌、Cookie、完整原始对话或未筛选工具输出。
- 项目链接必须使用包含 `project_id` 的限定路径，禁止生成跨项目歧义裸链接。
<!-- CODEX-OBSIDIAN-PROTOCOL:END -->
