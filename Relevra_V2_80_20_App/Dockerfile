FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RELEVRA_ONNX_DIR=/opt/relevra-encoder \
    RELEVRA_DATA_DIR=/var/data OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false RAYON_NUM_THREADS=1

WORKDIR /app
COPY requirements_inference.txt requirements_web.txt ./
RUN python -m pip install --no-cache-dir -r requirements_inference.txt

# Full-precision ONNX export and tokenizer from the same pinned MiniLM revision.
ADD --checksum=sha256:be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 \
    https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/tokenizer.json /opt/relevra-encoder/tokenizer.json
ADD --checksum=sha256:6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452 \
    https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx/model.onnx /opt/relevra-encoder/encoder.onnx

COPY . .
RUN python -c "from model_v2 import ReviewedV2Matcher; ReviewedV2Matcher().embed('Smoke test')"

CMD ["python", "serve_render.py"]
