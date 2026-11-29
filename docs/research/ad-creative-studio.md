# Ad Creative Studio

## Purpose

Flow 2 generates placement-tuned ad creatives for a seller's product or artwork. It is a hybrid pipeline combining Meta's native models (SAM 3.1 for segmentation, Muse Spark for creative briefs, Muse Image for generation) with optional ComfyUI workflows for open-weight variant generation ([AGENTS.md §4](AGENTS.md), [src/services/ad_creative.py](src/services/ad_creative.py)).

## Pipeline stages

### 1. SAM 3.1 segmentation

The seller's product photo is sent to `sam-3.1` via `/v1/responses`, which returns bounding-box coordinates (`<|box;x1=...;y1=...;x2=...;y2=...|>`) and a mask (`<|mask;...|>`). The mask defines a cutout PNG of the product, isolating it from the background. This is essential: Muse Image 1.0 can alter product details, so the seller must compare outputs with the original. The SAM call uses `response_format={"type": "json_object"}` and is the single point where an image goes into the pipeline ([src/clients/meta.py](src/clients/meta.py), [AGENTS.md §3](AGENTS.md)).

### 2. Muse Spark creative brief

Muse Spark 1.3 reads the `CompetitorBrief` (from Flow 1) plus `ProductInfo` (title, description, brand notes) and writes placement-tuned creative briefs. The system prompt defines the role: "a direct-response creative director for independent artists and handmade shop owners advertising on Instagram and Facebook." It produces:

- A `CreativeBrief` with `EditableCreativeVariant` entries — each a proposed ad with `headline` (120 chars), `primary_text` (600 chars), `image_prompt`, and `target_audience`
- Placement-specific copy: Facebook feed, Instagram feed, Instagram story, or Reels cover
- Scene backdrop prompts for Muse Image generation

The brief is parsed with `CreativeBrief.model_validate_json(...)`, with one retry on failure ([AGENTS.md §6](AGENTS.md)).

### 3. Muse Image 1.0 generation

Muse Image generates the primary lifestyle creatives. It uses the `/v1/responses` endpoint with `reasoning: {effort: "high"}`, accepting `input_text` + `input_image` pairs and returning both a reasoning summary trace and a base64 image generation call. This powers the three Meta Model API Playground workflows: *Product visuals*, *Restore image*, and *Multi-Image combine* — all with zero Comfy Cloud subscription ([AGENTS.md §3](AGENTS.md)).

The `PLACEMENT_MUSE_SIZE` map converts placements to image dimensions:

| Placement | Muse size | Aspect ratio |
|-----------|-----------|-------------|
| facebook_feed | 1024×1024 | 1:1 |
| instagram_feed | 1024×1280 | 4:5 |
| instagram_story | 1024×1792 | 9:16 |
| reels_cover | 1024×1792 | 9:16 |

Dimensions are defined in `src/services/ad_creative.py`.

### 4. ComfyUI variants (optional)

When `COMFYUI_BASE_URL` is configured, the service runs open-weight `FLUX.1-Krea-dev` and `FLUX.1-Fill-dev` workflows for gallery wall relighting and placement-native aspect ratios. The `ComfyUIClient` (`src/clients/comfyui.py`) loads API-format workflow graphs from `workflows/`, uploads reference/mask images via `/upload/image`, fills input node parameters, submits via `POST /prompt`, polls `/history/{prompt_id}`, and downloads outputs via `/view`. Supported workflows include:

- `sam3_segment`: SAM 3.1 Multiplex for text-prompted artwork segmentation
- `krea3_scene_edit`: Krea 3 for regional collector scene restaging & relighting
- `placement_outpaint`: FLUX.1-Fill for placement-native aspect ratios

Workflow JSON templates live in `workflows/` (9 total, including sam3, krea3, krea2, ideogram4, ltx2.5, minimax_h3). The service fills node values and submits via the ComfyUI HTTP API.

## Output model

The `CreativeSet` model (`src/models/creative.py`) contains:

```
CreativeSet {
  creatives: list[Creative]   # image path/URL, prompt used, suggested headline, model
  brief: CreativeBrief        # the creative brief that guided generation
  variant_count: int          # number of variants produced
}
```

Generated images go in `outputs/` (gitignored). Only deliberate demo assets in `data/samples/` are committed.

## Security and safety

- Product images capped at 10 MB (`MAX_PRODUCT_IMAGE_BYTES`)
- Generated images are stored in a gitignored `outputs/` directory
- The seller must compare outputs with the original (SAM mask enables cutout verification)
- Muse Image can alter product details — this is a documented limitation, not a bug ([src/services/ad_creative.py](src/services/ad_creative.py))

## Layering

```
/api/creative.py (route: POST /generate-ads)
  → ad_creative.py (service: SAM → Spark brief → Image → ComfyUI)
    → meta.py (client: SAM 3.1, Muse Spark chat_structured, Muse Image /v1/responses)
    → comfyui.py (client: workflow JSON loading, /upload/image, /prompt, /history, /view)
  → creative.py (Pydantic models: CreativeSet, Creative, CreativeBrief, ProductInfo, PlacementSpec)
```

## OSS inspiration

The Creative Studio borrows the *segmentation-then-generation* pattern from open-weight SAM models, which are Apache-2.0 licensed. For image prompting and scene composition, the approach draws from the Muse Image Playground patterns (*Product visuals*, *Restore image*, *Multi-Image combine*) rather than from any third-party project. MJML (MIT) is noted as a future tool for email renderings, though not yet integrated.
