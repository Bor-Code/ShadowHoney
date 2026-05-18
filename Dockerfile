FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN python3 -c "import paramiko; key = paramiko.RSAKey.generate(2048); key.write_private_key_file('server.key')"

EXPOSE 2222 8080 2121 5000 8888

CMD ["python3", "main.py"]
