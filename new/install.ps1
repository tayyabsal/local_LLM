# NUST FAQ Chatbot - Dependency Fix
# Run this to fix the tensorflow backend error

Write-Host "=================================" -ForegroundColor Green
Write-Host "Fixing NUST FAQ Chatbot Dependencies" -ForegroundColor Green  
Write-Host "=================================" -ForegroundColor Green
Write-Host ""

Write-Host "Step 1: Uninstalling conflicting TensorFlow..." -ForegroundColor Yellow
python -m pip uninstall transformers torch tensorflow tensorflow-text -y --quiet

Write-Host "Step 2: Installing PyTorch (CPU)..." -ForegroundColor Yellow
python -m pip install torch==2.0.0 torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu --quiet

Write-Host "Step 3: Installing transformers..." -ForegroundColor Yellow
python -m pip install transformers==4.30.0 --quiet

Write-Host "Step 4: Installing remaining packages..." -ForegroundColor Yellow
python -m pip install sentence-transformers==2.2.2 chromadb==0.3.21 ollama==0.0.11 python-dotenv==1.0.0 --quiet

Write-Host ""
Write-Host "✅ Installation complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "1. Start Ollama: ollama serve (in new terminal)"
Write-Host "2. Index FAQs: python index.py"
Write-Host "3. Start chatbot: python chat.py"
