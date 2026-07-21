# CosmosProject

Cross-Modal Hidden Prompt Injection via Modality-Emergent Recombination Attacks

This project studies a multimodal prompt-injection gap in modern "omni" models that accept images, audio, and text in the same conversation. In this sort of space, a malicious instruction can be split across two non-text modalities so that each input looks harmless on its own, but the model reconstructs an unsafe request only after fusing them.

## Why this matters

Prompt injection is usually discussed as a text problem, but multimodal systems change the attack surface. If a model can read instructions from an image or hear them in audio, then an attacker does not need to put the payload in typed text at all. That creates a blind spot for defenses that inspect each channel separately.

## Research direction

We are investigating whether image-plus-audio attacks can bypass existing safety filters in a way that is not covered by prior split attacks that still depend on text. Our working hypothesis is that safety alignment transfers poorly from text to visual and audio inputs, and that a recombined attack can evade single-modality detectors because the harmful instruction only exists in the fused representation.

## Planned experiments

The first target is Qwen-2.5-Omni-3B running locally in a white-box setting. From there, the project aims to:

1. Build composite attacks where the image and audio are benign in isolation.
2. Test which single-modality defenses fail to catch the combined request.
3. Compare white-box results with black-box omni systems when possible.
4. Explore mitigation strategies that judge the combined intent instead of scoring each modality separately.
