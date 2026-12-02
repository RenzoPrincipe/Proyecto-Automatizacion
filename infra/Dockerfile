# Imagen de la API + chat. En AWS el modelo se sirve aparte (endpoint compatible OpenAI),
# por eso esta imagen no necesita GPU: LLM_BACKEND=endpoint (o mock para demos).
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src LLM_BACKEND=endpoint RAG_BACKEND=chroma AUTOLAND_ENTORNO=produccion
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY configs ./configs
COPY data/seed ./data/seed
COPY data/knowledge ./data/knowledge
COPY data/sample_docs ./data/sample_docs
COPY models/heads ./models/heads
EXPOSE 8000
CMD ["uvicorn", "autoland.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
