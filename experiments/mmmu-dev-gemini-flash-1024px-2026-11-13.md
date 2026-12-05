# MMMU dev single-pass Gemini 3 Flash at 1024 px

[Configuration](mmmu-dev-gemini-flash-1024px-2026-11-13.toml) · [Completed control](../docs/experiment-handoff-2026-11-13.md)

The experiment tests whether preserving more image detail improves accuracy on
MMMU dev. It uses the same 141 questions and 149 images as the completed control.
Each image fits within 1024 × 1024 pixels with aspect ratio preserved and no
upscaling. The preparation reuses the control's JPEG encoder, image order,
question text, option order, and prompt. The output limit remains 1,024 tokens.

[Run instructions and cost estimate](mmmu-dev-https-2026-11-13.md)

Status on 13 November 2026: the hosted HTTPS probe returned `resolution_failed`
before a confirmed model call. This arm did not start.
