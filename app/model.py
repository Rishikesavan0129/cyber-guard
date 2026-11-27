"""Classifier loading. The real model is the transformer trained in the notebook (models/best)."""
import os
from pathlib import Path

SAFE_LABEL = os.getenv("SAFE_LABEL", "Not_offensive")


class StubClassifier:
    """Tiny rule-based stand-in for tests and wiring checks. NOT a real model."""
    WORDS = {"idiot", "loser", "stupid", "loosu", "mokka"}

    def predict(self, text: str):
        hit = any(w in text.lower().split() for w in self.WORDS)
        return ("Offensive_Targeted_Insult_Individual", 0.9) if hit else (SAFE_LABEL, 0.9)


class TransformerClassifier:
    def __init__(self, model_dir: str):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self.torch = torch
        self.max_len = int(os.getenv("MAX_LEN", "64"))
        self.tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)  # nosec B615 (local folder only)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_dir, local_files_only=True).float().eval()  # nosec B615 (local folder only)
        self.id2label = {int(k): v for k, v in self.model.config.id2label.items()}

    def predict(self, text: str):
        with self.torch.no_grad():
            enc = self.tok([text], truncation=True, max_length=self.max_len, return_tensors="pt")
            probs = self.torch.softmax(self.model(**enc).logits.float(), -1)[0]
        i = int(probs.argmax())
        return self.id2label[i], float(probs[i])


def load_classifier():
    if os.getenv("MODEL_BACKEND", "transformer") == "stub":
        return StubClassifier()
    model_dir = os.getenv("MODEL_DIR", "models/best")
    if not Path(model_dir).exists():
        raise RuntimeError(f"Model folder '{model_dir}' not found. Unzip the notebook's model there, "
                           "or set MODEL_BACKEND=stub for a wiring test.")
    return TransformerClassifier(model_dir)
