"""Load the evaluated V2 SVM and apply its frozen feature pipeline."""

import hashlib
import json
import os
import re
from pathlib import Path

import joblib
import pandas as pd
import sklearn

from calibrated_features import DENSE_COLUMNS
from extract_features import evidence, token_chunks

HERE = Path(__file__).resolve().parent
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
VERSION = "relevra-dataset-v2-80-20"


def verify_model():
    manifest = json.loads((HERE / "model" / "manifest.json").read_text(encoding="utf-8"))
    if sklearn.__version__ != manifest["scikit_learn"]:
        raise RuntimeError(f"Install scikit-learn=={manifest['scikit_learn']} for this model.")
    for name, expected in manifest["sha256"].items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"V2 artifact differs from the manifest: {name}")


def normalize_resume(text):
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email removed]", text)
    text = re.sub(r"(?<!\w)(?:\+?\d{1,3}[-. ]?)?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?!\w)",
                  "[phone removed]", text)
    return "".join(c for c in text if c in "\n\t" or ord(c) >= 32).strip()


class ReviewedV2Matcher:
    def __init__(self):
        verify_model()
        self.classifier = joblib.load(HERE / "model" / "hybrid_svm.joblib")
        self.match_column = list(self.classifier.classes_).index(1)
        encoder_directory = os.getenv("RELEVRA_ONNX_DIR")
        if encoder_directory:
            from onnx_encoder import OnnxEncoder

            self.encoder = OnnxEncoder(encoder_directory)
            self.embed = self.encoder.embed
        else:
            from sentence_transformers import SentenceTransformer

            self.encoder = SentenceTransformer(MODEL_ID, revision=REVISION, device="cpu")
            self.embed = self.embed_pytorch

    def embed_pytorch(self, text):
        return self.encoder.encode(token_chunks(text, self.encoder), batch_size=32,
                                   normalize_embeddings=True, convert_to_numpy=True,
                                   show_progress_bar=False)

    def predict(self, resume, jd):
        resume = normalize_resume(resume)
        jd = jd.strip()
        values, details = evidence({"context_text": resume}, {"context_text": jd})
        similarity = self.embed(resume) @ self.embed(jd).T
        values.update(
            sbert_best_chunk_similarity=float(similarity.max()),
            sbert_mean_chunk_similarity=float(similarity.mean()),
            resume_lexical=" ".join(resume.casefold().split()),
            jd_lexical=" ".join(jd.casefold().split()),
        )
        features = pd.DataFrame([values], columns=["resume_lexical", "jd_lexical", *DENSE_COLUMNS])
        probability = float(self.classifier.predict_proba(features)[0, self.match_column])
        skills = [{
            "skill": item["skill"],
            "evidence_states": item["states"] or ["unmentioned"],
            "excerpts": [{"status": span["status"], "text": span["text"]} for span in item["spans"][:12]],
        } for item in details]
        return {"match_probability": probability, "skill_evidence": skills, "model_version": VERSION}
