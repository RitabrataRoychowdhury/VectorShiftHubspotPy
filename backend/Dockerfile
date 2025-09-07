# ------------ Stage 1: Builder ------------
    FROM python:3.11-slim AS builder

    # Avoid writing pyc files and ensure output is flushed immediately
    ENV PYTHONDONTWRITEBYTECODE=1 \
        PYTHONUNBUFFERED=1
    
    # Create working directory
    WORKDIR /app
    
    # Install system dependencies for building Python packages and pycurl
    RUN apt-get update && apt-get install -y \
        build-essential \
        gcc \
        libcurl4-openssl-dev \
        libffi-dev \
        libssl-dev \
        && rm -rf /var/lib/apt/lists/*
    
    # Copy the requirements and install dependencies
    COPY requirements.txt .
    RUN pip install --upgrade pip \
        && pip install --no-cache-dir -r requirements.txt
    
    # ------------ Stage 2: Runtime ------------
    FROM python:3.11-slim
    
    ENV PYTHONDONTWRITEBYTECODE=1 \
        PYTHONUNBUFFERED=1
    
    WORKDIR /app
    
    # Install runtime shared libraries (required for pycurl and cryptography)
    RUN apt-get update && apt-get install -y \
        libcurl4-openssl-dev \
        libssl-dev \
        libffi-dev \
        && rm -rf /var/lib/apt/lists/*
    
    # Copy installed packages from builder
    COPY --from=builder /usr/local/lib/python3.11 /usr/local/lib/python3.11
    COPY --from=builder /usr/local/bin /usr/local/bin
    
    # Copy your application code
    COPY . .
    
    # Expose port for FastAPI
    EXPOSE 8000
    
    # Start the FastAPI app
    CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
    