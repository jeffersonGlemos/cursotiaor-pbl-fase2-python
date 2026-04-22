FROM python:3.12-alpine

WORKDIR /app

# Dependências de build para Oracle client e pandas
RUN apk add --no-cache gcc musl-dev libaio

COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

COPY . .

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
