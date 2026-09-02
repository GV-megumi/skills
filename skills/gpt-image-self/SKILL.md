---
name: "gpt-image-self"
description: "Generate or edit raster images through the user's self-hosted OpenAI-compatible image endpoint. Use when the user explicitly asks for $gpt-image-self, asks to use a custom URL/key for GPT Image, or wants image generation after the built-in image tool is unavailable. Supports photos, illustrations, textures, sprites, mockups, variants, edits, and cutouts. Do not use for repo-native SVG/vector/code assets or visuals better built directly in HTML/CSS/canvas."
---

# GPT Image Self Skill

Generate and edit images with the same prompt-shaping, asset-selection, validation, and output-handling workflow as Codex's built-in `imagegen` skill. The transport is the bundled CLI and an OpenAI-compatible endpoint configured by the user.

## Connection contract

This skill has one execution route: `scripts/image_gen.py`.

The script reads both connection values only from:

```text
~/.codex/gpt-image-self.yaml
```

On Windows this normally resolves to `C:\Users\<user>\.codex\gpt-image-self.yaml`.

Required top-level YAML fields:

```yaml
url: "https://your-image-endpoint.example/v1"
key: "your-secret-key"
```

Rules:

- Never read image credentials or the image base URL from `auth.json`, `config.toml`, model caches, environment variables, or other provider configuration.
- Never print, echo, log, or include the `key` in commands or chat.
- Never ask the user to paste the key into chat. Ask them to edit the YAML locally and confirm when ready.
- Pass the loaded values explicitly to the OpenAI SDK as `base_url` and `api_key`.
- Do not silently fall back to the built-in image tool or another image service when this route fails.
- A missing, malformed, or incomplete YAML file blocks live requests, but `--dry-run` remains available for validating prompts and arguments.

Read `references/config.md` when creating or troubleshooting the YAML file.

## CLI surface

The bundled CLI exposes three subcommands:

- `generate`: one prompt, optionally multiple variants with `--n`.
- `edit`: one or more input images, optional mask, and one prompt.
- `generate-batch`: multiple distinct prompt jobs from JSONL.

Always use the bundled script; do not create one-off SDK runners. Do not modify the script during an image task. If a capability is missing, explain the gap before changing the skill.

Use the isolated interpreter installed for this skill on this machine:

```powershell
& 'D:\Documents\Codex\.conda-envs\gpt-image-self\python.exe' -s "$env:CODEX_HOME\skills\gpt-image-self\scripts\image_gen.py" <subcommand> <arguments>
```

If `CODEX_HOME` is unset, resolve the skill under `$HOME\.codex\skills\gpt-image-self`. Read `references/cli.md` for complete commands and flags.

## When to use

- Generate a new bitmap image: concept art, product shot, cover, website hero, game asset, sprite, illustration, mockup, or infographic.
- Generate a new image using references for style, composition, mood, or subject guidance.
- Edit an existing image: inpainting, lighting/weather change, background replacement, object removal, compositing, or cutout.
- Produce several variants of one asset or many distinct assets.

## When not to use

- Extending or matching an existing SVG/vector icon set, logo system, or illustration library in a repository.
- Creating simple shapes, diagrams, wireframes, or icons better produced directly in SVG, HTML/CSS, or canvas.
- Making a small edit when an editable native source already exists.
- Any task where the user clearly wants deterministic code-native output instead of a generated bitmap.

## Decision tree

First decide intent:

- No input images: use `generate`.
- Existing image whose contents must be changed while preserving specified parts: use `edit`.
- Images supplied only as visual references: use `edit` because the Image API transports references as image inputs; describe each input's reference-only role and state what must not be copied literally.
- Multiple input images to combine or guide one result: use `edit` and label every image's role.

Then decide execution strategy:

- One prompt, one result: `generate` or `edit` with `--n 1`.
- Variants of the same prompt: one request with `--n`.
- Different assets or prompts: separate `generate-batch` JSONL jobs. Do not use `--n` as a substitute for distinct prompts.

Assume generation unless the user clearly asks to change or reference an existing image.

## Workflow

1. Decide `generate`, `edit`, or `generate-batch`.
2. Decide whether the result is preview-only or must be consumed by the current project.
3. Collect prompt(s), exact text, constraints, avoid items, and all input images.
4. Label every input image as reference, edit target, mask, or compositing/support input.
5. Inspect local input images with `view_image` before constructing an edit prompt.
6. Shape the request into the shared prompt schema below. Preserve specific user instructions; add only details that materially help a generic prompt.
7. Choose model, size, quality, format, and output path. Default to `gpt-image-2`; never switch to `gpt-image-1.5` without confirmation unless the user explicitly requested it.
8. For edits, state invariants explicitly and repeat them on every iteration.
9. Run `--dry-run` first for complicated, batch, masked, or high-cost requests. Then run the live request when the YAML is valid.
10. Inspect every output with `view_image`; validate subject, style, composition, text, alpha behavior, invariants, and avoid items.
11. Iterate with one targeted change at a time.
12. Save project-bound deliverables in the workspace. Do not leave an asset referenced by project code only in a temporary or personal-skill directory.
13. Do not overwrite existing assets unless explicitly requested; otherwise use a stable sibling name such as `hero-v2.png`.
14. Render final images inline when useful and report the final paths, prompt(s), model, and that the `gpt-image-self` route was used.

## Prompt augmentation

Reformat prompts into a concise production-oriented spec. Do not invent creative requirements.

Specificity policy:

- For a detailed prompt, preserve and normalize it.
- For a generic prompt, add tasteful composition, lighting, framing, polish, or intended-use guidance only when it materially improves the result.
- Do not add extra characters, objects, brands, slogans, palettes, story beats, or arbitrary side-specific placement not implied by the user.

## Use-case taxonomy

Use one exact slug per request.

Generate:

- `photorealistic-natural` — candid/editorial scenes with natural lighting and texture.
- `product-mockup` — product, packaging, catalog, or merchandise concepts.
- `ui-mockup` — app/web mockups and wireframes; state fidelity.
- `infographic-diagram` — structured diagrams and infographics with text.
- `scientific-educational` — learning visuals with labels and accuracy constraints.
- `ads-marketing` — campaign concepts and ad creative.
- `productivity-visual` — slides, charts, workflows, and business visuals.
- `logo-brand` — bitmap logo/mark exploration.
- `illustration-story` — comics, children's art, and narrative scenes.
- `stylized-concept` — style-driven concept art or 3D renders.
- `historical-scene` — period-accurate scenes.

Edit:

- `text-localization` — replace in-image text while preserving layout.
- `identity-preserve` — lock face, body, pose, or product identity.
- `precise-object-edit` — remove or replace a specific element.
- `lighting-weather` — change only time, season, lighting, or atmosphere.
- `background-extraction` — transparent background or clean cutout.
- `style-transfer` — apply reference style while changing subject/scene.
- `compositing` — merge images with matched lighting and perspective.
- `sketch-to-render` — convert drawing or line art to a rendered image.

## Shared prompt schema

Use only the fields that help:

```text
Use case: <taxonomy slug>
Asset type: <where the asset will be used>
Primary request: <user's request>
Input images: <Image 1: role; Image 2: role> (optional)
Scene/backdrop: <environment>
Subject: <main subject>
Style/medium: <photo/illustration/3D/etc.>
Composition/framing: <wide/close/top-down; placement>
Lighting/mood: <lighting and mood>
Color palette: <palette notes>
Materials/textures: <surface details>
Text (verbatim): "<exact text>"
Constraints: <must keep/must avoid>
Avoid: <negative constraints>
```

Notes:

- `Asset type` and `Input images` are prompt scaffolding, not CLI flags.
- `Scene/backdrop` is visual content; the CLI `--background` flag controls output transparency behavior.
- Quote exact text and specify typography and placement. For difficult words, spell them letter by letter and require verbatim rendering.
- For multi-image inputs, refer to images by index and role.
- If one missing detail truly blocks success, ask; otherwise proceed.

## Prompting best practices

- Structure as scene/backdrop → subject → details → constraints.
- Include intended use to set composition and polish.
- Use camera and composition terms for photorealism.
- For edits, use “change only X; keep Y unchanged” and repeat invariants.
- Use single-change follow-ups to reduce drift.
- Read `references/prompting.md` for principles and `references/sample-prompts.md` for reusable recipes.

## Model and size guidance

Default to `gpt-image-2` for new work.

- It supports `quality=low|medium|high|auto`.
- Use `low` for fast drafts and thumbnails; use `medium`, `high`, or `auto` for finals, dense text, diagrams, identity-sensitive edits, or high-resolution output.
- It always uses high input fidelity; do not set `input_fidelity` with this model.
- Valid sizes are `auto` or `WIDTHxHEIGHT` when the longest edge is at most 3840 px, both edges are multiples of 16, aspect ratio is at most 3:1, and total pixels are between 655,360 and 8,294,400.
- Common sizes: `1024x1024`, `1536x1024`, `1024x1536`, `2048x2048`, `2048x1152`, `3840x2160`, `2160x3840`, and `auto`.
- Square drafts are usually fastest.

Read `references/image-api.md` before using less common API controls.

## Transparent image requests

`gpt-image-2` does not support native `background=transparent` on the Image API.

- Keep `gpt-image-2` and request a flat chroma-key background when local alpha extraction is acceptable; then run `scripts/remove_chroma_key.py` and inspect the edges.
- If true native transparency is required or chroma removal is unsuitable, explain the tradeoff and ask before switching to `gpt-image-1.5` with `background=transparent` and PNG/WebP.
- Never silently switch models or pretend a visually plain background contains alpha.

## Output conventions

- Use `work/imagegen/` or `tmp/imagegen/` only for prompts, JSONL, masks, and intermediate files; remove disposable intermediates when done.
- Put final deliverables under the user- or project-designated output directory.
- Use `--out` or `--out-dir`; keep filenames descriptive and stable.
- For projectless Codex tasks, use the user-facing output directory supplied by the current app context.
- Preserve output bytes exactly unless the user requests conversion or resizing.

## Dependencies

Use the isolated Conda environment at `D:\Documents\Codex\.conda-envs\gpt-image-self`. It contains the `openai` SDK and Pillow. Do not install these packages into global Python, Conda `base`, or user site-packages.

If that environment is missing or broken, recreate or repair an isolated environment on `D:` after checking the user's dependency policy. Do not silently install packages during an image-generation request.

## Reference map

- `references/config.md`: exclusive YAML configuration contract and troubleshooting.
- `references/prompting.md`: prompt-shaping principles.
- `references/sample-prompts.md`: copy/paste prompt recipes.
- `references/cli.md`: CLI usage and examples.
- `references/image-api.md`: model and Image API parameter reference.
- `references/codex-network.md`: endpoint/network troubleshooting.
- `scripts/image_gen.py`: OpenAI-compatible image CLI using only `gpt-image-self.yaml` for URL and key.
- `scripts/remove_chroma_key.py`: local chroma-key-to-alpha helper.
