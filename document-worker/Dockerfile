FROM python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7 AS application
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        tesseract-ocr=5.3.0-2 \
        tesseract-ocr-spa=1:4.1.0-2 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 briefcite \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin briefcite
WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt
COPY ai_summary.py demo_raw_capture.py ocr.py processor.py worker.py summary-sections.json ./
RUN install -d -o 10001 -g 10001 -m 700 /app/ai-demo-raw

FROM application AS test
COPY evals ./evals
COPY requirements-dev.txt ./requirements-dev.txt
RUN pip install --no-cache-dir --requirement requirements-dev.txt
COPY tests ./tests
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM application AS runtime
USER 10001:10001
EXPOSE 8081
CMD ["python", "-u", "worker.py"]
