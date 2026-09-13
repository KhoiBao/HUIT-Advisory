import os
import uuid
import logging
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timezone, timedelta
vn_timezone = timezone(timedelta(hours=7))
import PyPDF2
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph
from services.vector_service import (
    convert_to_vector,
    convert_to_vectors_batch,
    MODEL_NAME,
    EMBEDDING_DIMENSION,
)

# Configure logging
logging.basicConfig(level=logging.INFO)

# Constants
ALLOWED_EXTENSIONS = {".txt", ".docx", ".pdf", ".xlsx", ".xls"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
MIN_CHUNK_SIZE = 100
MAX_CHUNK_SIZE = 5000
DEFAULT_CHUNK_SIZE = 1000
CHUNK_OVERLAP = 100


def is_allowed_file(filename: str) -> bool:
    """Check if file extension is allowed"""
    return os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS


def read_txt_file(file_path: str) -> str:
    """Read content from TXT file with UTF-8 encoding"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return content
    except UnicodeDecodeError:
        # Fallback to latin-1 if UTF-8 fails
        try:
            with open(file_path, "r", encoding="latin-1") as f:
                content = f.read()
            logging.warning(f"⚠️ Used latin-1 encoding for: {file_path}")
            return content
        except Exception as e:
            raise ValueError(f"Error reading TXT: {str(e)}")
    except Exception as e:
        raise ValueError(f"Error reading TXT: {str(e)}")


def read_docx_file(file_path: str) -> str:

    try:
        doc = Document(file_path)
        content_parts = []
        para_count = 0
        table_count = 0

        # Iterate through all elements in document body
        for element in doc.element.body:
            if isinstance(element, CT_P):
                # This is a paragraph
                para = Paragraph(element, doc)
                text = para.text.strip()
                if text:
                    style_name = para.style.name if para.style else ''
                    if style_name.startswith('Heading '):
                        try:
                            level = min(6, max(1, int(style_name.split()[-1])))
                            text = '#' * level + ' ' + text
                        except ValueError:
                            pass
                    content_parts.append(text)
                    para_count += 1

            elif isinstance(element, CT_Tbl):
                # This is a table
                table = Table(element, doc)
                # Extract table content row by row
                for row_index, row in enumerate(table.rows):
                    row_texts = [
                        cell.text.strip().replace('\n', '<br>').replace('|', '\\|') for cell in row.cells
                    ]
                    if row_texts:
                        content_parts.append('| ' + ' | '.join(row_texts) + ' |')
                        if row_index == 0:
                            content_parts.append('| ' + ' | '.join(['---'] * len(row_texts)) + ' |')
                table_count += 1

        content = "\n".join(content_parts)
        logging.info(
            f"✓ Read DOCX file: {file_path} ({len(content)} chars, {
                para_count
            } paragraphs, {table_count} tables)"
        )
        return content

    except Exception as e:
        raise ValueError(f"Error reading DOCX: {str(e)}")


def read_pdf_file(file_path: str) -> str:
    """Read content from PDF file - MULTI-PAGE EXTRACTION"""
    try:
        content_parts = []

        with open(file_path, "rb") as file:
            pdf_reader = PyPDF2.PdfReader(file)
            num_pages = len(pdf_reader.pages)

            for page_num in range(num_pages):
                try:
                    page = pdf_reader.pages[page_num]
                    text = page.extract_text()

                    if text and text.strip():
                        # Normalize text from each page
                        normalized = normalize_text(text)
                        content_parts.append(normalized)

                except Exception as page_error:
                    logging.warning(
                        f"⚠️ Could not read page {page_num + 1}: {str(page_error)}"
                    )
                    continue

        if not content_parts:
            raise ValueError("No text content extracted from PDF")

        content = "\n\n".join(content_parts)
        logging.info(
            f"✓ Read PDF file: {file_path} ({len(content)} chars from {
                num_pages
            } pages)"
        )
        return content

    except PyPDF2.errors.PdfReadError as e:
        raise ValueError(f"Failed to parse PDF: {str(e)}")
    except Exception as e:
        raise ValueError(f"Error reading PDF: {str(e)}")


def read_xls_file(file_path: str) -> str:
    """Read legacy XLS and modern XLSX files with their matching engine."""
    try:
        import pandas as pd

        extension = os.path.splitext(file_path)[1].lower()
        engine = "xlrd" if extension == ".xls" else "openpyxl"
        df = pd.read_excel(file_path, engine=engine)

        # Convert DataFrame to string representation
        content_parts = []

        # Add column headers
        if not df.empty:
            headers = " | ".join([str(col) for col in df.columns])
            content_parts.append(headers)
            content_parts.append("-" * len(headers))  # Separator

            # Add data rows
            for _, row in df.iterrows():
                row_text = " | ".join(
                    [str(val) if pd.notna(val) else "" for val in row]
                )
                if row_text.strip():  # Only add non-empty rows
                    content_parts.append(row_text)

        content = "\n".join(content_parts)
        logging.info(f"✓ Read XLS file: {file_path} ({len(content)} chars)")
        return content

    except ImportError:
        raise ValueError(
            "Missing required Excel library. Please install pandas, xlrd (XLS), and openpyxl (XLSX)."
        )
    except Exception as e:
        raise ValueError(f"Error reading XLS file: {str(e)}")


def normalize_text(text: str) -> str:
    """
    Normalize text content: remove excess whitespace, standardize newlines

    ENHANCEMENTS:
    - Replace multiple spaces with single space
    - Standardize line endings
    - Remove trailing/leading whitespace from each line
    - Remove empty lines
    """
    try:
        # Standardize line endings and split into lines
        lines = text.splitlines()
        
        # Clean each line: trim whitespace and collapse multiple spaces
        cleaned_lines = []
        for line in lines:
            # Collapse multiple spaces within the line
            cleaned_line = " ".join(line.split()).strip()
            if cleaned_line:
                cleaned_lines.append(cleaned_line)
        
        # Rejoin with newlines
        return "\n".join(cleaned_lines)
    except Exception as e:
        logging.warning(f"⚠️ Text normalization failed: {str(e)}")
        return text


def read_file_content(file_path: str, file_extension: str) -> str:
    """
    Read and normalize file content based on extension

    Returns: Normalized text content
    """
    if file_extension == ".txt":
        content = read_txt_file(file_path)
    elif file_extension == ".docx":
        content = read_docx_file(file_path)
    elif file_extension == ".pdf":
        content = read_pdf_file(file_path)
    elif file_extension in [".xlsx", ".xls"]:
        content = read_xls_file(file_path)
    else:
        raise ValueError(f"Unsupported file type: {file_extension}")

    # Normalize the extracted content
    normalized_content = normalize_text(content)
    logging.info(
        f"✓ Content normalized: {len(content)} → {len(normalized_content)} chars"
    )

    return normalized_content


def validate_chunk_size(chunk_size: int) -> int:
    """
    Validate and adjust chunk_size to be within allowed range

    Returns: Adjusted chunk_size
    """
    if chunk_size < MIN_CHUNK_SIZE:
        logging.warning(
            f"⚠️ chunk_size {chunk_size} < {MIN_CHUNK_SIZE}, using {MIN_CHUNK_SIZE}"
        )
        return MIN_CHUNK_SIZE
    elif chunk_size > MAX_CHUNK_SIZE:
        logging.warning(
            f"⚠️ chunk_size {chunk_size} > {MAX_CHUNK_SIZE}, using {MAX_CHUNK_SIZE}"
        )
        return MAX_CHUNK_SIZE
    return chunk_size


def _create_merged_chunks(chunks: List[str], window_size: int = 1) -> List[Dict]:
    """
    Merge each chunk with adjacent chunks for context window.
    Returns list of dicts with original chunk + merged_text.
    """
    merged_chunks = []
    for i, chunk in enumerate(chunks):
        start = max(0, i - window_size)
        end = min(len(chunks), i + window_size + 1)
        
        merged_text = "\n---\n".join(chunks[j] for j in range(start, end))
        
        merged_chunks.append({
            "text": chunk,
            "merged_text": merged_text,
            "merge_window": f"{start}-{end-1}",
            "original_chunk_index": i,
        })
    
    return merged_chunks


def chunk_text(
    text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> List[str]:
    """
    Split text into chunks with overlap, respecting sentence boundaries

    ENHANCED FEATURES:
    - Validates chunk_size (100-5000)
    - Attempts to break at sentence boundaries (., !, ?)
    - Overlap support to preserve context between chunks (NO DATA LOSS)
    - Detailed logging

    IMPORTANT: With overlap, chunks will have overlapping content to preserve context.
    This means the FULL TEXT is covered, no data is lost.

    Returns: List of text chunks (with overlap between consecutive chunks)
    """
    # Validate chunk_size
    chunk_size = validate_chunk_size(chunk_size)

    logging.info(
        f"📄 Chunking text: {len(text)} chars with chunk_size={chunk_size}, overlap={
            overlap
        }"
    )

    if len(text) <= chunk_size:
        logging.info(f"✓ Text fits in single chunk (no splitting needed)")
        return [text]

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        # Calculate end position
        end = min(start + chunk_size, text_length)

        # If this is not the last chunk, try to break at sentence boundary
        if end < text_length:
            # Look for sentence endings within the last 50% of chunk
            search_start = start + chunk_size // 2
            chunk_text = text[search_start:end]

            # Try to find last sentence ending (., !, ?, \n\n)
            last_sentence_end = max(
                chunk_text.rfind(". "),
                chunk_text.rfind("! "),
                chunk_text.rfind("? "),
                chunk_text.rfind(".\n"),
                chunk_text.rfind("\n\n"),
            )

            # If found a good break point, use it
            if last_sentence_end > 0:
                end = search_start + last_sentence_end + 1

        # Extract chunk
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
            logging.debug(
                f"  Chunk {len(chunks)}: chars {start}-{end} (length={len(chunk)})"
            )

        # Move start position with overlap to preserve context
        # This ensures NO DATA LOSS between chunks
        if end >= text_length:
            break
        start = max(start + 1, end - min(overlap, (end - start) // 2))

    total_chars = sum(len(c) for c in chunks)
    logging.info(
        f"✓ Created {len(chunks)} chunks (total {total_chars} chars including overlaps)"
    )

    return chunks


def process_file_for_qdrant(
    file_path: str,
    filename: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    metadata: Dict = None,
    parsing_mode: str = "chunk",  # 'chunk', 'structured', or 'full'
) -> Tuple[List[Dict], str, Dict, Optional[Dict]]:
    """
    Process file and prepare data for Qdrant insertion

    All modes index token-bounded children linked to complete parent text.
    - 'chunk': heading-aware children with a caller-specified character ceiling
    - 'structured': hierarchical sections and tables
    - 'full': one logical document parent, multiple searchable children

    Features:
    - Full content extraction (no truncation)
    - Dynamic chunk size from API
    - Hierarchical structured parsing support
    - Detailed logging
    - Comprehensive stats
    - Error handling

    Args:
        file_path: Path to uploaded file
        filename: Original filename
        chunk_size: Characters per chunk (from API request, used only in 'chunk' mode)
        metadata: Additional metadata (title, tags, etc.)
        parsing_mode: 'chunk' (default), 'structured', or 'full'

    Returns:
        Tuple of (points_data, file_id, stats, tree_structure)
        - points_data: List of dicts with {id, vector, payload}
        - file_id: Unique file identifier (UUID)
        - stats: Processing statistics
        - tree_structure: Hierarchical tree JSON (only if parsing_mode='structured', else None)
    """
    try:
        logging.info(f"🚀 Processing file: {filename} (mode: {parsing_mode})")

        # Get file extension
        file_extension = os.path.splitext(filename)[1].lower()

        # Validate file
        if not is_allowed_file(filename):
            raise ValueError(
                f"File type not allowed: {file_extension}. Supported: {
                    ', '.join(ALLOWED_EXTENSIONS)
                }"
            )

        # Read and normalize file content
        logging.info(f"📖 Reading {file_extension} file...")
        content = read_file_content(file_path, file_extension)

        if not content or len(content.strip()) == 0:
            raise ValueError("File is empty or contains no readable text")

        content_length = len(content)
        logging.info(f"✓ Successfully read {content_length} characters")

        # Generate unique file ID
        file_id = str(uuid.uuid4())

        from services.document_parser import parse_and_create_points, create_hierarchical_points
        metadata = dict(metadata or {})
        metadata['parsing_mode'] = parsing_mode
        metadata.setdefault('version', file_id)
        if parsing_mode == 'full':
            # One logical document, multiple bounded searchable vectors.
            section = {
                'uuid': str(uuid.uuid4()), 'title': metadata.get('title') or 'Tài liệu',
                'section': 'document', 'parent': None, 'parent_section_id': None,
                'level': 0, 'content': content, 'path': 'document',
            }
            points = create_hierarchical_points([section], filename, file_id, metadata)
            stats = {'content_length': len(content), 'num_points': len(points),
                     'num_sections': 1, 'mode': 'full_document', 'schema_version': 2}
            return points, file_id, stats, None
        if parsing_mode not in ('chunk', 'structured'):
            raise ValueError('Unsupported parsing mode')
        points, tree, stats = parse_and_create_points(
            content, filename, file_id, metadata,
            max_chars=validate_chunk_size(chunk_size) if parsing_mode == 'chunk' else 5000)
        return points, file_id, stats, tree if parsing_mode == 'structured' else None
    except Exception:
        logging.exception('File processing failed: %s', filename)
        raise


def validate_file_size(file) -> bool:
    """Validate file size"""
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)

    if file_size > MAX_FILE_SIZE:
        logging.warning(f"File too large: {file_size} bytes (max: {MAX_FILE_SIZE})")
        return False

    return True


def get_file_stats(file_path: str) -> Dict:
    """Get file statistics"""
    file_size = os.path.getsize(file_path)
    file_extension = os.path.splitext(file_path)[1].lower()

    return {
        "size": file_size,
        "size_mb": round(file_size / (1024 * 1024), 2),
        "extension": file_extension,
    }
