"""Analyze one car photo with the models and thresholds from the notebooks."""

import argparse
from collections import Counter
from contextlib import redirect_stdout
import json
from math import ceil, floor
import os
from pathlib import Path
import sys
import warnings

from PIL import Image, ImageOps

SEVERITY_PROMPTS = {
    "Есть серьёзные повреждения": [
        "a photo of a car wreck with major structural damage",
        "a photo of a crashed car with a severely crushed front or rear end",
        "a photo of a wrecked car with a collapsed roof or cabin",
        "a photo of a severely damaged car with a broken wheel or axle",
    ],
    "Нет видимых серьёзных повреждений": [
        "a photo of an intact car in good condition",
        "a photo of a car with minor scratches on the bodywork",
        "a photo of a car with a small cosmetic dent and an intact body",
        "a photo of a car with a scuffed bumper and intact wheels",
    ],
}

YOLOE_LABELS = {
    "crack in a car body panel": "crack",
    "dent in a car body panel": "dent",
    "shattered car window": "glass shatter",
    "broken car headlight or taillight": "lamp broken",
    "scratch in car paint": "scratch",
    "flat car tire": "tire flat",
}

DAMAGE_PROMPTS = {
    "crack": ("a cracked car body panel", "an intact car body panel"),
    "dent": ("a dented car body panel", "a smooth undented car body panel"),
    "glass shatter": ("a shattered car window", "an intact car window"),
    "lamp broken": ("a broken car headlight or taillight", "an intact car headlight or taillight"),
    "scratch": ("scratches in car paint", "smooth car paint with no scratches"),
    "tire flat": ("a flat car tire", "a properly inflated car tire"),
}


def load_weights(model_type, path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return model_type(str(path))


def detect_car(detector, image, device):
    car_id = next(key for key, name in detector.names.items() if name == "car")
    boxes = detector.predict(image, classes=[car_id], conf=0.01, device=device, verbose=False)[0].boxes
    accepted = boxes[boxes.conf >= 0.25]
    detection = {
        "model": "YOLO11n",
        "detected": bool(len(accepted)),
        "bestConfidence": max(boxes.conf.tolist(), default=None),
        "selectedConfidence": None,
        "cropBox": None,
    }
    if len(accepted):
        index = accepted.xywh[:, 2:].prod(dim=1).argmax().item()
        left, top, right, bottom = accepted.xyxy[index].tolist()
        detection["cropBox"] = (
            max(0, floor(left)), max(0, floor(top)),
            min(image.width, ceil(right)), min(image.height, ceil(bottom)),
        )
        detection["selectedConfidence"] = accepted.conf[index].item()
    return detection


def segment(model, image, device, labels):
    result = model.predict(image, imgsz=640, conf=0.25, retina_masks=True, device=device, verbose=False)[0]
    polygons = result.masks.xy if result.masks is not None else []
    instances = []
    for index, box in enumerate(result.boxes):
        label = result.names[int(box.cls.item())]
        instances.append({
            "label": labels.get(label, label),
            "confidence": box.conf.item(),
            "boxXyxy": box.xyxy[0].tolist(),
            "maskPolygonXy": polygons[index].tolist() if len(polygons) else [],
        })
    return {"counts": dict(Counter(item["label"] for item in instances)), "instances": instances}


def classify(model, processor, crop, device, options, sigmoid_severity=False):
    import torch

    model.to(device).eval()
    size = model.config.vision_config.image_size
    target_size = (size, size)
    gray = (127, 127, 127)
    severity_image = ImageOps.pad(crop, target_size, method=Image.Resampling.BICUBIC, color=gray)
    damage_image = ImageOps.pad(crop, target_size, color=gray)
    severity_text = [prompt for group in SEVERITY_PROMPTS.values() for prompt in group]
    damage_text = [f"a photo of {prompt}" for pair in DAMAGE_PROMPTS.values() for prompt in pair]
    severity_inputs = processor(text=severity_text, images=severity_image, return_tensors="pt", **options).to(device)
    damage_inputs = processor(text=damage_text, images=damage_image, return_tensors="pt", **options).to(device)
    with torch.inference_mode():
        severity_logits = model(**severity_inputs).logits_per_image[0]
        damage_logits = model(**damage_inputs).logits_per_image[0]

    if sigmoid_severity:
        severity_logits = severity_logits.sigmoid()
    group_sizes = [len(group) for group in SEVERITY_PROMPTS.values()]
    severity_scores = torch.stack([group.mean() for group in severity_logits.split(group_sizes)])
    if not sigmoid_severity:
        severity_scores = severity_scores.softmax(dim=0)

    damage_scores = dict(zip(DAMAGE_PROMPTS, damage_logits.reshape(-1, 2).softmax(dim=1)[:, 0].tolist()))
    return {
        "heavy": severity_scores[0].item() >= severity_scores[1].item(),
        "severityScores": dict(zip(SEVERITY_PROMPTS, severity_scores.tolist())),
        "damageScores": damage_scores,
        "flags": [label for label, score in damage_scores.items() if score >= 0.60],
    }


def analyze(image, models):
    import torch
    from ultralytics import YOLO, YOLOE

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    detector = load_weights(YOLO, models / "yolo11n.pt")
    detection = detect_car(detector, image, device)
    assessment = {"car": detection, "segmentation": {}, "classification": {}}
    if not detection["detected"]:
        return assessment

    crop = image.crop(detection["cropBox"])
    assessment["segmentation"]["YOLO-seg"] = segment(
        load_weights(YOLO, models / "damage segmentation.pt"), crop, device, {},
    )
    yoloe = load_weights(YOLOE, models / "yoloe-11s-seg.pt")
    yoloe.load_prompt_embeddings(models / "yoloe-11s-damage-prompts.npz")
    assessment["segmentation"]["YOLOE"] = segment(yoloe, crop, device, YOLOE_LABELS)

    from transformers import AutoImageProcessor, AutoModel, CLIPModel, CLIPProcessor, GemmaTokenizer, SiglipProcessor

    clip_id = "openai/clip-vit-base-patch32"
    clip_cache = {"cache_dir": models / "clip", "local_files_only": True}
    assessment["classification"]["CLIP"] = classify(
        CLIPModel.from_pretrained(clip_id, use_safetensors=False, **clip_cache),
        CLIPProcessor.from_pretrained(clip_id, **clip_cache),
        crop, device, {"padding": True},
    )

    siglip_id = "google/siglip2-base-patch16-224"
    siglip_cache = {"cache_dir": models / "siglip2", "local_files_only": True}
    siglip_processor = SiglipProcessor(
        AutoImageProcessor.from_pretrained(siglip_id, **siglip_cache),
        GemmaTokenizer.from_pretrained(siglip_id, **siglip_cache),
    )
    assessment["classification"]["SigLIP 2"] = classify(
        AutoModel.from_pretrained(siglip_id, **siglip_cache),
        siglip_processor, crop, device, {"padding": "max_length", "max_length": 64},
        sigmoid_severity=True,
    )
    return assessment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", type=Path)
    parser.add_argument("models", type=Path)
    args = parser.parse_args()

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(args.photo, formats=("JPEG", "PNG", "WEBP")) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return 3

    os.environ.setdefault("YOLO_CONFIG_DIR", str(args.models.resolve().parent / "tmp"))
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

    with redirect_stdout(sys.stderr):
        assessment = analyze(image, args.models)
    print(json.dumps(assessment, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
