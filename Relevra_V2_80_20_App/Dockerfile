FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/opt/relevra-hf \
    RELEVRA_DATA_DIR=/var/data OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false

WORKDIR /app
COPY requirements_v2.txt requirements_web.txt ./
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.8.0+cpu" \
    && python -m pip install --no-cache-dir -r requirements_v2.txt

COPY . .
RUN python -c "from model_v2 import ReviewedV2Matcher; ReviewedV2Matcher()"
ENV HF_HUB_OFFLINE=1

CMD ["python", "serve_render.py"]
