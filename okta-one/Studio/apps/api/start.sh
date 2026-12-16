#!/bin/bash

echo "🚀 Starting Python FastAPI service for Open Agent Platform..."

# Navigate to API directory
cd "$(dirname "$0")"

# Install dependencies if not already installed
echo "📦 Installing Python dependencies..."
# Vendor packages (observability, feature-flags) must be installed first
pip install ../../../libs/python/observability/ ../../../libs/python/feature-flags/
pip install -r requirements.txt

# Start the FastAPI server
echo "🔥 Starting FastAPI server on port 8000..."
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
