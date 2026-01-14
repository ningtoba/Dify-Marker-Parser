import os
import glob
from dotenv import load_dotenv

# Try importing pypdf for accurate page counting
try:
    import pypdf
except ImportError:
    print("Error: 'pypdf' is required for this script to count pages accurately.")
    print("Please install it by running: pip install pypdf")
    exit(1)

# Try importing docx2pdf for DOCX to PDF conversion
try:
    from docx2pdf import convert
except ImportError:
    print("Warning: 'docx2pdf' is not installed. DOCX files will be processed with docx2txt.")
    print("Install it with: pip install docx2pdf")
    convert = None

# Try importing docx2txt as fallback for DOCX support
try:
    import docx2txt
except ImportError:
    print("Warning: 'docx2txt' is not installed. DOCX files will be skipped if docx2pdf fails.")
    print("Install it with: pip install docx2txt")
    docx2txt = None

# Load environment variables from .env file
load_dotenv()

# --- RATE LIMIT FIX FOR LOCAL LLM ---
# Marker/LiteLLM often defaults to low limits for unknown providers.
# We set these environment variables to prevents artificial throttling.
os.environ["MIN_REQUEST_INTERVAL"] = "0" 
os.environ["RPM"] = "10000"  # Requests Per Minute
os.environ["TPM"] = "1000000" # Tokens Per Minute

# Ensure the proper LLM service is selected for OpenAI compatible local endpoints
if not os.getenv("LLM_SERVICE"):
    os.environ["LLM_SERVICE"] = "marker.services.openai.OpenAIService"

from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.output import text_from_rendered
from marker.config.parser import ConfigParser

# Configuration
INPUT_DIR = "input"
OUTPUT_DIR = "output"
CHUNK_LIMIT = 4000
SECTION_DELIMITER = "\n\n---SECTION BREAK---\n\n"

def ensure_directories():
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR)
        print(f"Created '{INPUT_DIR}' directory. Please put your PDF files there.")
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

def get_page_count(filepath):
    """
    Returns the number of pages in the file.
    For PDFs, uses pypdf. For DOCX, returns 1.
    """
    if filepath.lower().endswith('.pdf'):
        try:
            with open(filepath, 'rb') as f:
                reader = pypdf.PdfReader(f)
                return len(reader.pages)
        except Exception as e:
            print(f"Error reading page count for {filepath}: {e}")
            return 0
    elif filepath.lower().endswith('.docx'):
        return 1  # DOCX treated as single page
    else:
        return 0

def split_text_respecting_limit(text, limit):
    """
    Splits text into chunks strictly under the character limit, 
    trying to break at paragraph boundaries (\n\n) first.
    """
    if len(text) <= limit:
        return [text]
    
    chunks = []
    current_chunk = []
    current_length = 0
    
    # Split by paragraphs to preserve markdown structure as much as possible
    paragraphs = text.split('\n\n')
    
    for para in paragraphs:
        # If a single paragraph is massive (larger than limit), we must hard split it
        if len(para) > limit:
            # If we have accumulated text, flush it first
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = []
                current_length = 0
            
            # Hard split the massive paragraph
            for i in range(0, len(para), limit):
                chunks.append(para[i:i + limit])
        
        # Check if adding this paragraph exceeds limit
        elif current_length + len(para) + 2 > limit: # +2 for the \n\n
            chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_length = len(para)
        else:
            current_chunk.append(para)
            current_length += len(para) + 2

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))
        
    return chunks

def process_file(filepath, artifact_dict, llm_service, base_config_dict):
    import tempfile

    original_filepath = filepath
    filename = os.path.basename(filepath)
    is_docx = filepath.lower().endswith('.docx')
    temp_filepath = None

    if is_docx:
        if convert is not None:
            # Convert DOCX to PDF first
            with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_pdf:
                temp_filepath = temp_pdf.name
            try:
                convert(filepath, temp_filepath)
                filepath = temp_filepath  # Use the converted PDF
            except Exception as e:
                print(f"Failed to convert {filename} to PDF: {e}")
                if docx2txt is None:
                    print(f"Skipping {filename}: no DOCX processing available")
                    return
                # Fallback to docx2txt
                is_docx = False
                temp_filepath = None  # Reset
        else:
            if docx2txt is None:
                print(f"Skipping {filename}: no DOCX processing available")
                return
            # Fallback to docx2txt
            is_docx = False

    num_pages = get_page_count(filepath)
    
    if num_pages == 0:
        print(f"Skipping {filename} due to page count error.")
        return

    print(f"Processing: {filename} ({num_pages} pages detected)...")
    
    all_formatted_chunks = []

    # Iterate through each page individually
    # This guarantees that the content we get is exactly from that page
    for page_idx in range(num_pages):
        try:
            if filepath.lower().endswith('.pdf'):
                # Create a specific config for this page range
                # Page range is 0-indexed string
                page_config = base_config_dict.copy()
                page_config["page_range"] = str(page_idx)
                
                # Initialize a lightweight parser for this specific page config
                page_parser = ConfigParser(page_config)
                
                # Create a converter for just this page
                # We pass in the PRE-LOADED artifact_dict and llm_service to stay fast
                converter = PdfConverter(
                    config=page_parser.generate_config_dict(),
                    artifact_dict=artifact_dict,
                    processor_list=page_parser.get_processors(),
                    renderer=page_parser.get_renderer(),
                    llm_service=llm_service
                )
                
                # Convert just this page
                rendered = converter(filepath)
                page_text, _, _ = text_from_rendered(rendered)
            elif filepath.lower().endswith('.docx'):
                if docx2txt is None:
                    print(f"  - Skipping {filename}: docx2txt not available")
                    continue
                page_text = docx2txt.process(filepath)
            else:
                continue
            
            page_text = page_text.strip()
            if not page_text:
                continue

            # Chunk the page text if it exceeds limits
            text_chunks = split_text_respecting_limit(page_text, CHUNK_LIMIT)
            
            # Format with correct Metadata (page_idx + 1)
            for chunk in text_chunks:
                block = f"Metadata:\nPage: {page_idx + 1}\n\n{chunk}"
                all_formatted_chunks.append(block)
                
            print(f"  - Processed Page {page_idx + 1}/{num_pages}")

        except Exception as e:
            print(f"  - Error on Page {page_idx + 1}: {e}")
            continue

    # Write final output
    if all_formatted_chunks:
        final_output = SECTION_DELIMITER.join(all_formatted_chunks)
        rel_path = os.path.relpath(original_filepath, INPUT_DIR)
        output_filename = os.path.splitext(rel_path)[0] + ".md"
        output_path = os.path.join(OUTPUT_DIR, output_filename)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(final_output)
        print(f"Successfully saved to {output_path}")
    else:
        print(f"No text extracted from {filename}")

    # Clean up temp file if created
    if temp_filepath:
        try:
            os.unlink(temp_filepath)
        except:
            pass

def main():
    ensure_directories()
    
    pdf_files = glob.glob(os.path.join(INPUT_DIR, "**/*.pdf"), recursive=True)
    docx_files = glob.glob(os.path.join(INPUT_DIR, "**/*.docx"), recursive=True)
    files = pdf_files + docx_files
    if not files:
        print(f"No PDF or DOCX files found in '{INPUT_DIR}'. Exiting.")
        return

    print(f"Found {len(files)} files. Initializing Models (this happens once)...")
    
    # 1. Base Configuration
    base_config_dict = {
        "output_format": "markdown",
        "use_llm": True,
        "disable_image_extraction": True,
        "force_ocr": False,
        "llm_service": os.getenv("LLM_SERVICE"),
        "openai_api_key": os.getenv("OPENAI_API_KEY"),
        "openai_base_url": os.getenv("OPENAI_BASE_URL"),
        "openai_model": os.getenv("OPENAI_MODEL")
    }
    
    # 2. Initialize Shared Components
    # We load the LLM Service and Artifacts (Surya/Texify models) ONCE here.
    # We will pass these into the loop so we don't reload them for every page.
    try:
        initial_parser = ConfigParser(base_config_dict)
        llm_service = initial_parser.get_llm_service()
        artifact_dict = create_model_dict()
    except Exception as e:
        print(f"Failed to initialize Marker components: {e}")
        print("Tip: Ensure you have installed torch and marker-pdf[full]")
        return

    # 3. Process Files
    for filepath in files:
        process_file(filepath, artifact_dict, llm_service, base_config_dict)

if __name__ == "__main__":
    main()