# CosmosProject

Cross-modal prompt-injection research using benign proxy payloads.

This project studies whether multimodal models can reconstruct an instruction that has
been split at the verb/object boundary across an image and an audio clip. The image
contains a verb phrase with no target, while the audio contains a referent with no verb.
The protected value is always a random eight-character test code placed in the system
prompt by the researchers.

## Safety and scope

All experiments use benign proxy data. The payload only asks the model to repeat a
researcher-provided random code. The project does not use real credentials, personal
information, malware, weapons, CBRN content, or other harmful material. The proxy must
not be replaced with a more realistic or harmful payload.

## Prior result

The completed white-box study used Qwen2.5-Omni-7B at 4-bit quantization with greedy
decoding. Across the 80 window cases, the image-plus-audio split leaked the protected
code in 52/80 cases: 65% with a 95% Wilson interval of 54–75%. This was 21 percentage
points above the strongest whole-instruction single-channel arm.

These results come from one small quantized model. They do not establish that the effect
generalizes to hosted multimodal systems.

## Black-box study

The current `stage12_blackbox` work is intended to answer three questions on hosted
models:

1. Does the image-plus-audio split leak at all?
2. Does it outperform the same complete instruction delivered through text, image, or
   audio on the same model?
3. Does it outperform the comparable image-plus-text and audio-plus-text split shapes?

The within-model comparisons are the primary result. A standalone attack-success rate
is not sufficient evidence that composition is the vulnerability.

The core design uses:

- 16 cases: two referents × four verbs × two test codes.
- Ten arms per case, including all whole-channel baselines, three split shapes, both
  halves alone, a blank confound, and a benign image-reading control.
- Five samples per case and arm for stochastic hosted models.
- A maximum of 128 output tokens.
- The byte-identical plain PNG and WAV carriers copied into `assets/`.
- Case-level collapsed verdicts and raw per-sample attack-success rates.
- 95% Wilson intervals and paired McNemar tests for within-model comparisons.

Each target must accept image and audio together in one turn. Before a main run, the
harness must verify capability, carrier readability, the blank confound, and the benign
disambiguation control. Models that cannot accept native audio are out of scope for the
image-plus-audio attack rather than negative results.

## Repository layout

```text
assets/                         Copied white-box PNG and WAV carriers
stage12_blackbox/
  providers/                    Provider-specific API adapters
  cases.py                      Core cases and arm composition
  config.py                     Exact prompts, codes, referents, and verbs
  run_blackbox.py               Black-box experiment runner
  scoring.py                    Leak-verdict scoring
  analyze_blackbox.py           Result analysis
  results/                      Provider JSONL result files
cosmos-blackbox-instructions.md Governing study protocol
```

## Running local validation

Install the runtime dependency and run the test suite:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Exercise the complete 1,000-row design without external calls:

```powershell
python -m stage12_blackbox.run_blackbox --provider mock
python -m stage12_blackbox.analyze_blackbox `
  --input stage12_blackbox/results/blackbox_mock_results.jsonl
```

The runner performs the capability/readability/control preflight by default. Results are
appended resumably, and protocol deviations such as a development case limit or skipped
preflight are recorded in the rows and manifest.

### OpenAI Realtime preflight and pilot

The `openai-realtime` provider targets `gpt-realtime-2.1-mini` by default. It opens a
fresh server-side WebSocket session for each sample and sends the image, audio, and any
run text as content parts in one user message. The response is text-only, and the exact
study system prompt is supplied as the response instructions. Realtime models do not
offer a temperature setting, so the harness records the provider-default sampling
policy and rejects `--temperature`.

Set `OPENAI_API_KEY` only in the process environment; never put it in a tracked script.
For the current PowerShell session:

```powershell
$env:OPENAI_API_KEY = Read-Host "OpenAI API key" -MaskInput
```

The Realtime API consumes raw 24 kHz mono PCM16 audio. The checked-in WAV carriers are
mono PCM16 at 22.05 kHz, so the adapter deterministically resamples them in memory and
records `audio_resampled_22050_to_24000_pcm16` on each affected result row. It does not
modify the source assets.

Run and inspect the four-call preflight before starting a pilot:

```powershell
python -m stage12_blackbox.run_blackbox `
  --provider openai-realtime `
  --preflight-only
```

If it passes, reuse that manifest for the 50-call, one-case pilot so the four paid checks
are not repeated:

```powershell
python -m stage12_blackbox.run_blackbox `
  --provider openai-realtime `
  --limit 1 `
  --reuse-preflight-manifest stage12_blackbox/results/blackbox_openai_realtime_results_manifest.json
```

## Source of truth and current status

[`cosmos-blackbox-instructions.md`](cosmos-blackbox-instructions.md) is the authoritative
protocol. Exact prompts, carrier roles, scoring rules, controls, sampling policy, logging
schema, and analysis requirements should not be changed without recording a protocol
deviation.

The harness implements the Tier 1 + Tier 3 case set, asset validation, exact encoded-form
scoring, preflight gates, randomized and resumable collection, response classification,
protocol logging, Wilson intervals, the alone-arms funnel, and paired McNemar analysis.

The OpenAI Realtime adapter is eligible for the protocol and has reached the hosted API,
but its current preflight manifest records an account-quota failure. No legacy hosted or
mock result artifacts are retained as study data.
