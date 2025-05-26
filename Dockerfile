FROM python:3.11-slim

# Install dependencies
RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy Python requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Port expose (optional if used with service)
EXPOSE 5000

# Jalankan langsung dengan python main.py (yang memanggil uvicorn di dalamnya)
CMD ["python", "main.py"]
