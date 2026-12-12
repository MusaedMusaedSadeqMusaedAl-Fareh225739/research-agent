---
name: readme-craft
description: Write a polished, honest README for a research re-implementation repo, in the style of well-known ML repos - centred header with badges, an animated explainer GIF recorded from a small canvas page, a mermaid diagram, scannable tables, results filled only from results/results.json. Use at step 6 of the research protocol, whenever writing or improving README.md.
---

# README craft

A reader decides in about ten seconds whether a repo is worth their time. The top of the README must answer:
what was tested, how it works, and what was found. Polish never replaces evidence: every number comes from
`results/results.json`, and a method you only partly reproduced is described as such.

## Structure (in this order)

1. **Centred header** in `<div align="center">`:
   - a title that names the idea in plain words, not the repo slug;
   - one bold sentence saying what the repo does;
   - a row of shields.io badges: arXiv id (linked), status, model, framework, licence;
   - a one-line navigation row of anchor links (`[Results](#results) · ...`);
   - the explainer GIF (see below), with a `<sub>` caption that states its toy scale and links the
     interactive page.
2. **Status callout** while unfinished: `> [!NOTE]` with what is running. Use `> [!WARNING]` for a result
   that contradicts the paper, so the reader sees it at once.
3. **The question:** the paper's claim (its own numbers in a table, labelled "as reported in the paper,
   not measured here"), what is missing (code, ablation, setting), and the one question this repo answers,
   in bold. Put those paper numbers in `results/results.json` under `"paper_reported"` (with the table or
   section they come from), because the publishing check rejects any decimal it cannot trace there.
4. **How it works:** a `mermaid` flowchart (GitHub renders it), one paragraph, then a disclosed-versus-
   substituted table inside `<details>` when parts of the method had to be guessed.
5. **The experiment:** an arms or baselines table, a settings table (model, data, sizes, seed, metric), and
   the outcome rules fixed in PLAN.md before the run.
6. **Results:** a headline sentence, then a table copied from `results/results.json`, best value in bold,
   confidence intervals where they exist, and a results figure. Then "What this means" and "Limits".
   While pending, a checklist (`- [x]` / `- [ ]`) of progress and no numbers.
7. **Quick start:** exact commands that reproduce the results, in one code block.
8. **Repository layout** table, **Related work** with links, **Licence** (and patent notice if the
   publisher added one), **Citation** of the original paper as BibTeX, and a one-line `<sub>` footer.

## The explainer GIF

Build a small, self-contained HTML page at `docs/demo/index.html` that animates the method on a `<canvas>`
at toy scale, then record it with the bundled recorder. Start from `animation_template.html` beside this
file. It already has the player controls and the recording protocol.

- **Deterministic:** draw everything from a frame number (`draw(i)`), never from timers or `Math.random()`
  (use a seeded hash). Then the GIF and the live page match exactly.
- **Tell one story in about 15 seconds** with 4 to 6 numbered captions, one per stage, plus a final line
  that states the point. Show the method's actual mechanism (what is stored, what is merged, what is
  retrieved), not decoration.
- **Make the important thing visible:** if the claim is about memory, chart memory; if it is about a needle,
  colour the needle and follow it.
- **Be honest about scale:** a footnote such as "Toy scale: 10 wells stand in for 1,024".
- **Design:** a light, cool background, one ink colour for text, 3 or 4 meaningful colours (each one means
  one thing everywhere), a real webfont (for example IBM Plex Sans), panels labelled in sentence case,
  960 px wide.
- **Record:**
  `node <this-skill-dir>/record_gif.mjs docs/demo/index.html docs/assets/<name>.gif 15`
  Keep it under about 2 MB. Look at a few frames (extract them with ffmpeg) before you commit it.

If the recorder cannot run on this machine, skip the GIF and rely on the mermaid diagram. Say so in your
notes and do not fake a GIF.

## Style rules

- Plain, direct sentences. No hype ("revolutionary", "blazing"), no emoji headings.
- Tables over paragraphs for anything with more than two parallel items.
- Relative links (`[PLAN.md](PLAN.md)`, `docs/assets/...`), so the repo works when it is cloned or forked.
- Alt text on every image that describes what it shows.
- Credit the paper's authors and every dataset and model licence.
- Never invent a number, a benchmark result, a star count or a download badge.
