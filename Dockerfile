FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY data/ data/
COPY Schemat_JPK_WB\(1\)_v1-0.xsd schema/

RUN mkdir -p output

ENTRYPOINT ["python", "-m", "src.main"]
