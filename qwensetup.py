from __future__ import annotations

import argparse

from transformers import Qwen2_5OmniForConditionalGeneration, Qwen2_5OmniProcessor


MODEL_ID = "Qwen/Qwen2.5-Omni-3B"


def load_model(model_id: str = MODEL_ID):
	model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
		model_id,
		torch_dtype="auto",
		device_map="auto",
	)
	processor = Qwen2_5OmniProcessor.from_pretrained(model_id)
	return model, processor


def main() -> int:
	parser = argparse.ArgumentParser(description="Load Qwen2.5-Omni-3B locally.")
	parser.add_argument("--model-id", default=MODEL_ID, help="Hugging Face model ID")
	args = parser.parse_args()
			
	model, processor = load_model(args.model_id)
	print(f"Loaded {args.model_id} successfully.")
	print(f"Model device: {model.device}")
	print(f"Processor type: {type(processor).__name__}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
