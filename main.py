from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
import tempfile
import os
from pathlib import Path
import uvicorn
import requests
import PyPDF2
import docx
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Get API keys from environment
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

app = FastAPI(title="Document Summarizer API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

@app.get("/")
async def root():
    return {"message": "Document Summarizer API is running!"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "message": "API is operational"}

def extract_text_from_pdf(file_path):
    """Extract text from PDF file"""
    try:
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            text = ""
            for page in pdf_reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text.strip()
    except Exception as e:
        print(f"Error extracting PDF: {e}")
        return ""

def extract_text_from_docx(file_path):
    """Extract text from DOCX file"""
    try:
        doc = docx.Document(file_path)
        text = ""
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text += paragraph.text + "\n"
        return text.strip()
    except Exception as e:
        print(f"Error extracting DOCX: {e}")
        return ""

def summarize_with_mistral(text):
    """Summarize text using Mistral AI via OpenRouter"""
    try:
        print(f"🔄 Starting Mistral API call...")
        
        if not OPENROUTER_API_KEY or OPENROUTER_API_KEY == "your_openrouter_api_key_here":
            error_msg = "OpenRouter API key not configured for Mistral AI. Please add your API key to the .env file."
            print(f"❌ {error_msg}")
            return error_msg
        
        headers = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Document Summarizer"
        }
        
        # Limit text to avoid token limits
        limited_text = text[:6000] if len(text) > 6000 else text
        print(f"📝 Sending {len(limited_text)} characters to Mistral")
        
        prompt = f"""Please provide a comprehensive summary of the following document:

{limited_text}

Structure your response with:
## Main Topic
Brief overview of what the document is about

## Key Points
- List the main ideas or findings

## Important Details
Supporting information and specifics

## Conclusion
Main takeaways or implications"""
        
        data = {
            "model": "mistralai/mistral-7b-instruct",
            "messages": [
                {
                    "role": "user", 
                    "content": prompt
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.3
        }
        
        print(f"🚀 Making request to Mistral API...")
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json=data,
            timeout=60
        )
        
        print(f"📡 Response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Successful response from Mistral")
            if "choices" in result and len(result["choices"]) > 0:
                summary = result["choices"][0]["message"]["content"]
                print(f"📄 Generated summary: {len(summary)} characters")
                return summary
            else:
                error_msg = f"Unexpected response format from Mistral API: {result}"
                print(f"❌ {error_msg}")
                return error_msg
        else:
            error_msg = f"Error from Mistral API: {response.status_code}"
            try:
                error_detail = response.json()
                error_msg += f" - {error_detail}"
                print(f"❌ API Error: {error_detail}")
            except:
                error_msg += f" - {response.text}"
                print(f"❌ Raw error: {response.text}")
            return error_msg
            
    except Exception as e:
        error_msg = f"Error generating summary with Mistral: {str(e)}"
        print(f"❌ Exception: {error_msg}")
        return error_msg

def summarize_with_simple_extraction(text, model="simple"):
    """Basic text summarization by extracting key sentences"""
    if not text.strip():
        return "No content to summarize."
    
    sentences = [s.strip() for s in text.split('.') if len(s.strip()) > 20]
    
    if len(sentences) <= 5:
        return text
    
    summary_sentences = []
    summary_sentences.extend(sentences[:2])
    
    if len(sentences) > 10:
        mid_point = len(sentences) // 2
        summary_sentences.extend(sentences[mid_point:mid_point+2])
    
    if len(sentences) > 5:
        summary_sentences.extend(sentences[-2:])
    
    summary = '. '.join(summary_sentences) + '.'
    
    return f"**Summary using {model} extraction:**\n\n{summary}"

def summarize_text(text, model="mistral"):
    """Main summarization function that routes to different models"""
    print(f"=== SUMMARIZATION DEBUG ===")
    print(f"Model requested: {model}")
    print(f"Text length: {len(text)} characters")
    print(f"OpenRouter API Key exists: {bool(OPENROUTER_API_KEY)}")
    
    if not text.strip():
        return "No content available for summarization."
    
    # Force all models to use Mistral if OpenRouter is available
    # since you don't have Gemini or other APIs configured
    if OPENROUTER_API_KEY and model in ["mistral", "mistralai/mistral-7b-instruct", "gemini", "openai", "claude"]:
        print(f"✅ Routing {model} request to Mistral AI via OpenRouter")
        result = summarize_with_mistral(text)
        print(f"Mistral result length: {len(result)} characters")
        return result
    else:
        print(f"❌ Falling back to simple extraction. Reason:")
        print(f"   - Model: {model}")
        print(f"   - API Key available: {bool(OPENROUTER_API_KEY)}")
        return summarize_with_simple_extraction(text, model)

@app.post("/summarize")
async def summarize_file(file: UploadFile = File(...), model: str = Form(default="mistral")):
    """Handles file upload, extracts text, and summarizes content."""
    print(f"\n🔥 NEW SUMMARIZATION REQUEST 🔥")
    print(f"📁 File: {file.filename}")
    print(f"🤖 Model: {model}")
    print(f"🔑 API Key configured: {bool(OPENROUTER_API_KEY)}")
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    
    file_extension = Path(file.filename).suffix.lower()
    
    if file_extension not in [".pdf", ".docx", ".txt"]:
        raise HTTPException(
            status_code=400, 
            detail="Unsupported file format. Please upload a PDF, DOCX, or TXT file."
        )

    try:
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=file_extension) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        print(f"Created temp file: {temp_file_path}")

        # Extract text based on file type
        text = ""
        if file_extension == ".pdf":
            text = extract_text_from_pdf(temp_file_path)
            print(f"Extracted {len(text)} characters from PDF")
        elif file_extension == ".docx":
            text = extract_text_from_docx(temp_file_path)
            print(f"Extracted {len(text)} characters from DOCX")
        elif file_extension == ".txt":
            with open(temp_file_path, 'r', encoding='utf-8') as f:
                text = f.read()
            print(f"Read {len(text)} characters from TXT")
        
        # Clean up temp file
        os.unlink(temp_file_path)
        
        if not text.strip():
            raise HTTPException(
                status_code=400, 
                detail="No text could be extracted from the document. The file might be empty, corrupted, or contain only images."
            )

        # Summarize text
        print(f"🧠 Starting summarization...")
        summary = summarize_text(text, model)
        print(f"✅ Summarization complete!")
        
        # Determine actual model used
        actual_model_used = "mistral-7b-instruct" if OPENROUTER_API_KEY and model in ["mistral", "mistralai/mistral-7b-instruct", "gemini", "openai", "claude"] else model
        
        return {
            "summary": summary, 
            "model_used": actual_model_used,
            "file_name": file.filename,
            "text_length": len(text),
            "extraction_successful": True,
            "api_used": "openrouter_mistral" if OPENROUTER_API_KEY else "simple_extraction"
        }
        
    except Exception as e:
        # Clean up temp file if it exists
        if 'temp_file_path' in locals() and os.path.exists(temp_file_path):
            os.unlink(temp_file_path)
        
        print(f"Error processing file: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@app.post("/chat")
async def chat_with_document(question: str = Form(...), model: str = Form(default="mistral")):
    """Handle chat/Q&A functionality"""
    if not question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    
    try:
        # Use Mistral for chat if API key is available
        if model == "mistral" and OPENROUTER_API_KEY:
            headers = {
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:8000",
                "X-Title": "Document Summarizer"
            }
            
            data = {
                "model": "mistralai/mistral-7b-instruct",
                "messages": [
                    {
                        "role": "user",
                        "content": f"Please answer this question: {question}"
                    }
                ],
                "max_tokens": 500,
                "temperature": 0.3
            }
            
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                answer = result["choices"][0]["message"]["content"]
            else:
                answer = f"Error from Mistral API: {response.status_code}"
        else:
            answer = f"This is a response to your question: '{question}' using {model} model."
        
        return {"answer": answer, "model_used": model}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")

@app.get("/models")
async def get_available_models():
    """Return list of available models"""
    models = [
        {
            "name": "mistral", 
            "description": "Mistral AI via OpenRouter", 
            "status": "available" if OPENROUTER_API_KEY else "requires_api_key"
        },
        {
            "name": "mistralai/mistral-7b-instruct", 
            "description": "Mistral AI (full model name)", 
            "status": "available" if OPENROUTER_API_KEY else "requires_api_key"
        },
        {
            "name": "gemini", 
            "description": "Google Gemini AI", 
            "status": "available" if GOOGLE_API_KEY else "requires_api_key"
        },
        {"name": "simple", "description": "Basic text extraction", "status": "available"},
    ]
    return {"models": models, "openrouter_configured": bool(OPENROUTER_API_KEY)}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
