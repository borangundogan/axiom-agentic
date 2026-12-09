"""Optional, offline GTE reranking arm. Load only owner-approved local assets."""

from hashlib import file_digest
from math import isfinite


REVISION = "9ba3cad4568fc0c9299265c963d1eb11df23840d"
ASSETS = {
    "model.safetensors": "10ebaa49322dd7e01a13a91c49810939e3f91f231aceaa47fdf0cab3083954f6",
    "tokenizer.json": "d6f76fe13d42f80dcee0cb86a1aeb5f14f8909bb8a8782f7a4a4ad76697ef164",
    "config.json": "04d0512bf4b658a2a60d7e3a8b6cf4338fa363e912970dbccefc9dc15e7c18a1",
    "tokenizer_config.json": "6f00514620aff01ba8b7291b2394e98daca5be264cb743805232d9ae27494b2a",
    "special_tokens_map.json": "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835",
}


class GTEReranker:
    def __init__(self, path):
        for name, digest in ASSETS.items():
            with (path / name).open("rb") as file:
                if file_digest(file, "sha256").hexdigest() != digest:
                    raise ValueError(f"{name} does not match the pinned upstream revision")
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        torch.set_num_threads(4)
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        ).to(device="cpu", dtype=torch.float32).eval()

    def rerank(self, query, hits):
        pairs = [(i, f"{hit.memory.title}\n{hit.memory.content[span.start:span.end]}")
                 for i, hit in enumerate(hits) for span in hit.spans[:2]]
        scores = {}
        with self.torch.inference_mode():
            for start in range(0, len(pairs), 8):
                batch = pairs[start:start+8]
                tokens = self.tokenizer([query] * len(batch), [text for _, text in batch], padding=True,
                                        truncation=True, max_length=256, return_tensors="pt")
                preds = self.model(**tokens).logits.flatten().tolist()
                for (i, _), value in zip(batch, preds, strict=True):
                    if not isfinite(value):
                        raise ValueError("GTE returned a non-finite score")
                    scores[i] = max(scores.get(i, float("-inf")), value)
        return [hits[i] for i in sorted(range(len(hits)), key=lambda i: (-scores.get(i, float("-inf")), i))]
