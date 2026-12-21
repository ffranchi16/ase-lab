FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system --uid 10001 --no-create-home app
USER app
EXPOSE 5005
CMD ["flask", "--app", "app", "run", "--host=0.0.0.0", "--port=5005", "--cert=/run/secrets/cert", "--key=/run/secrets/key"]
