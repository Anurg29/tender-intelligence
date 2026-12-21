"""Transformer OCR adapter for handwritten/scanned pages.

TrOCR is deliberately optional: it is only invoked after normal text extraction
fails, and operators must enable the model explicitly.  Empty/uncertain OCR is
not indexed as reliable evidence.
"""

from collections.abc import Callable
from typing import Any


class OcrUnavailableError(RuntimeError):
    pass


def build_trocr_recognizer(model_name: str) -> Callable[[bytes], str]:
    processor: Any | None = None
    model: Any | None = None

    def recognize(png_bytes: bytes) -> str:
        nonlocal processor, model
        try:
            if processor is None or model is None:
                from transformers import TrOCRProcessor, VisionEncoderDecoderModel

                processor = TrOCRProcessor.from_pretrained(model_name)
                model = VisionEncoderDecoderModel.from_pretrained(model_name)
            from io import BytesIO

            from PIL import Image  # type: ignore[import-not-found]

            image = Image.open(BytesIO(png_bytes)).convert("RGB")
            pixel_values = processor(images=image, return_tensors="pt").pixel_values
            generated_ids = model.generate(pixel_values)
            return str(processor.batch_decode(generated_ids, skip_special_tokens=True)[0]).strip()
        except ImportError as exc:
            raise OcrUnavailableError(
                "Transformer OCR requires the 'ocr' dependency extra and model access."
            ) from exc

    return recognize
