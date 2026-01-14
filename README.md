# Marker Parser

A custom script for batch processing PDF and DOCX documents using the Marker library, converting them to structured Markdown with metadata.

## Features

- **Recursive Processing**: Automatically processes all PDF and DOCX files in the `input/` directory and its subdirectories.
- **DOCX Support**: Converts DOCX files to PDF first for optimal processing, with fallback to direct text extraction.
- **Structured Output**: Outputs Markdown files with page-level metadata and text chunking (under 4000 characters).
- **Directory Preservation**: Maintains the input folder structure in the `output/` directory.
- **LLM Integration**: Supports LLM services for enhanced accuracy (optional).

## Installation

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Ensure you have PyTorch installed (required by Marker):
   ```bash
   pip install torch torchvision torchaudio
   ```

## Usage

1. Place your PDF and/or DOCX files in the `input/` directory. The script will recursively find all supported files.

2. Configure environment variables (optional):
   - Copy `.env.example` to `.env`
   - Add your API keys for LLM features if desired

3. Run the script:
   ```bash
   python marker_parser.py
   ```

The script will create the `output/` directory if it doesn't exist and save processed Markdown files there.

## Output Format

Each output file contains:
- Page metadata (e.g., `Metadata:\nPage: 1\n\n`)
- Text content split into chunks
- Section delimiters between chunks

## Requirements

- Python 3.10+
- PyTorch
- Dependencies in `requirements.txt`

## Configuration

### Environment Variables

- `LLM_SERVICE`: LLM service class (default: marker.services.openai.OpenAIService)
- `OPENAI_API_KEY`: OpenAI API key
- `OPENAI_BASE_URL`: OpenAI base URL
- `OPENAI_MODEL`: OpenAI model name
- Other Marker-specific variables

### Script Constants

Edit `marker_parser.py` to modify:
- `INPUT_DIR`: Input directory (default: "input")
- `OUTPUT_DIR`: Output directory (default: "output")
- `CHUNK_LIMIT`: Maximum characters per chunk (default: 4000)
- `SECTION_DELIMITER`: Text separator between chunks

## Troubleshooting

- Ensure `input/` directory exists and contains supported files
- For DOCX processing, install `docx2pdf` (requires LibreOffice on Linux)
- If conversion fails, the script falls back to `docx2txt` for text extraction
- Check console output for error messages and processing status

## Dependencies

- marker-pdf[full]: Core conversion library
- python-dotenv: Environment variable loading
- pypdf: PDF page counting
- docx2pdf: DOCX to PDF conversion
- docx2txt: Fallback DOCX text extraction