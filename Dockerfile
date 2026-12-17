FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
RUN uv pip install --system langgraph==1.2.22 pydantic==2.14.3
COPY shop.py shop.html agent.py store.py rag.py ./
COPY data/policies/ ./data/policies/
ENV HOST=0.0.0.0 PORT=8765
EXPOSE 8765
USER 10001:10001
CMD ["python", "shop.py"]