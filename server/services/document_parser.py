
import re
import uuid
from typing import List, Dict, Tuple, Optional
import logging

logging.basicConfig(level=logging.INFO)


def detect_section_number(line: str) -> Optional[Tuple[str, str, int]]:
    pattern = r'^\s*(\d+(?:\.\d+)*)[\.\s]+\s*(.+)'
    match = re.match(pattern, line.strip())

    if match:
        section_number = match.group(1)  # e.g., "1.2.3"
        title = match.group(2).strip()    # e.g., "Tổng quan"
        level = section_number.count('.') + 1  # Count dots + 1 = level
        logging.info(f"🔍 Detected section: {section_number}. {
                     title} (level {level})")
        return (section_number, title, level)

    return None


def parse_sections_from_inline_text(content: str) -> List[Dict]:
    # Hỗ trợ cả "1. Tiêu đề" và "1 Tiêu đề", đảm bảo nằm ở đầu dòng
    pattern = r'(?:\n|^)\s*(\d+(?:\.\d+)*)[\.\s]+\s*'
    matches = list(re.finditer(pattern, content))

    if not matches:
        logging.warning("⚠️ No section patterns found!")
        return []

    sections = []

    for i, match in enumerate(matches):
        code = match.group(1)
        start_pos = match.start()

        # Extract text from after number to before next section (or end)
        if i < len(matches) - 1:
            next_start = matches[i + 1].start()
            section_text = content[match.end():next_start].strip()
        else:
            section_text = content[match.end():].strip()

        # Split into title and content
        # Title is first line or up to double newline
        lines = section_text.split('\n')
        title = lines[0].strip() if lines else ""
        section_content = '\n'.join(
            lines[1:]).strip() if len(lines) > 1 else ""
        # Nếu content trống mà có title, thì coi title chính là content (cho các dòng đơn như bảng)
        if not section_content and title:
            section_content = title

        level = code.count('.') + 1

        sections.append({
            'code': code,
            'title': title,
            'content': section_content,
            'level': level,
            'section_id': str(uuid.uuid4())
        })

        logging.info(f"🔍 Found section: {code}. {
                     title[:50]}... (level {level})")

    return sections


def parse_document_structure(content: str) -> Tuple[Dict, List[Dict]]:

    sections = parse_sections_from_inline_text(content)

    if not sections:
        logging.warning(
            "⚠️ NO SECTIONS DETECTED! Document may not have numbered structure.")
        logging.warning(f"⚠️ First 500 chars of document:\n{content[:500]}")
        return ({}, [])

    logging.info(f"📄 Parsed document: {
                 len(sections)} sections found in hierarchical structure")

    # Build tree structure
    root = {
        "title": "Document Root",
        "section": "",
        "level": 0,
        "content": "",
        "children": []
    }

    # Map to track nodes by code for parent lookup
    nodes_map = {"": root}

    # Build flat documents list
    flat_documents = []

    for sec in sections:
        # Find parent code
        parts = sec['code'].split('.')
        parent_code = '.'.join(parts[:-1]) if len(parts) > 1 else ""

        # Create node
        node = {
            "title": sec['title'],
            "section": sec['code'],
            "level": sec['level'],
            "content": sec['content'],
            "children": []
        }

        # Add to parent's children
        if parent_code in nodes_map:
            nodes_map[parent_code]['children'].append(node)

        # Store in map
        nodes_map[sec['code']] = node

        # Create flat document
        path_parts = []
        for i in range(1, len(parts) + 1):
            path_parts.append('.'.join(parts[:i]))
        path = ' > '.join(path_parts)

        flat_doc = {
            "uuid": sec['section_id'],
            "title": sec['title'],
            "section": sec['code'],
            "parent": parent_code if parent_code else None,
            "level": sec['level'],
            "content": sec['content'],
            "path": path,
            "embedding_text": f"{sec['title']}\n{sec['content']}"
        }

        flat_documents.append(flat_doc)

    return (root, flat_documents)


def _update_stack(stack: List[Tuple[str, Dict]], section_number: str, level: int):
    """
    Update stack to maintain correct parent hierarchy

    Example:
        Current stack: [("", root), ("1", node1), ("1.1", node1_1)]
        New section: "1.2" (level 2)
        Result stack: [("", root), ("1", node1)]
    """
    # Pop until we find the correct parent level
    # Parent level = current level - 1
    target_level = level - 1

    while len(stack) > 1:
        parent_section, parent_node = stack[-1]
        parent_level = parent_node["level"]

        if parent_level == target_level:
            # Found correct parent
            break
        elif parent_level > target_level:
            # Too deep, pop
            stack.pop()
        else:
            # parent_level < target_level, shouldn't happen in well-formed doc
            break


def _finalize_section(section: Dict, content_lines: List[str], stack: List, flat_documents: List[Dict]):
    """
    Finalize a section by setting its content and adding to flat list
    """
    # Join content lines
    content = '\n'.join(content_lines).strip()
    section["content"] = content

    # Create flat document entry
    section_number = section["section"]
    level = section["level"]

    # Determine parent section
    parent_section = ""
    if level > 1:
        # Parent is the section number without the last segment
        parts = section_number.split('.')
        if len(parts) > 1:
            parent_section = '.'.join(parts[:-1])

    # Build path (e.g., "1 > 1.2 > 1.2.3")
    path_parts = []
    if level == 1:
        path_parts = [section_number]
    else:
        parts = section_number.split('.')
        for i in range(len(parts)):
            path_parts.append('.'.join(parts[:i+1]))

    path = ' > '.join(path_parts)

    # Create embedding text: title + content
    embedding_text = f"{section['title']}\n{
        content}" if content else section['title']

    flat_doc = {
        "uuid": str(uuid.uuid4()),
        "title": section["title"],
        "section": section_number,
        "parent": parent_section,
        "level": level,
        "content": content,
        "path": path,
        "embedding_text": embedding_text
    }

    flat_documents.append(flat_doc)


def create_hierarchical_points(
    flat_documents: List[Dict],
    filename: str,
    file_id: str,
    metadata: Dict = None
) -> List[Dict]:
    """
    Convert flat documents to Qdrant points with embeddings

    Args:
        flat_documents: List of flat document dicts
        filename: Original filename
        file_id: Unique file identifier
        metadata: Additional metadata

    Returns:
        List of point dicts ready for Qdrant upsert
    """
    from services.vector_service import convert_to_vectors_batch, MODEL_NAME, EMBEDDING_DIMENSION
    from datetime import datetime

    points_data = []

    # BATCH EMBEDDING GENERATION for structured documents
    logging.info(f"🔢 Generating embeddings for {
                 len(flat_documents)} hierarchical sections in batches...")

    # Extract all embedding texts
    embedding_texts = [doc["embedding_text"] for doc in flat_documents]

    # Generate all embeddings in batches
    try:
        vectors = convert_to_vectors_batch(
            embedding_texts, batch_size=32, show_progress=True)
        logging.info(f"✓ Generated {len(vectors)
                                    } embeddings for structured sections")
    except Exception as e:
        logging.error(f"Failed to generate embeddings: {str(e)}")
        raise ValueError(f"Batch embedding generation failed: {str(e)}")

    # Create points with pre-generated embeddings
    current_time = datetime.utcnow().isoformat()

    # Get document title from metadata (passed from upload)
    document_title = metadata.get("title", filename) if metadata else filename

    for idx, (doc, vector) in enumerate(zip(flat_documents, vectors)):
        try:
            # Prepare payload
            payload = {
                "text": doc["content"],
                "content": doc["content"],
                "title": doc["title"],  # Section title
                "document_title": document_title,  # Document-level title
                "section": doc["section"],
                "parent_section": doc["parent"],
                "level": doc["level"],
                "path": doc["path"],
                "filename": filename,
                "file_id": file_id,
                "file_type": "structured_document",
                "doc_index": idx,
                "total_docs": len(flat_documents),
                "content_length": len(doc["content"]),
                # Enhanced metadata
                "created_at": current_time,
                "embedding_model": MODEL_NAME,
                "embedding_dimension": EMBEDDING_DIMENSION,
                "word_count": len(doc["content"].split())
            }

            # Add custom metadata
            if metadata:
                for key, value in metadata.items():
                    if key not in payload:
                        payload[key] = value

            # Create point
            point_data = {
                "id": doc["uuid"],  # Use document UUID as point ID
                "vector": vector,
                "payload": payload
            }

            points_data.append(point_data)

        except Exception as e:
            logging.error(f"Failed to process document section {
                          doc['section']}: {str(e)}")
            raise ValueError(f"Point creation failed for section {
                             doc['section']}: {str(e)}")

    logging.info(f"✓ Created {len(points_data)
                              } points from hierarchical structure")

    return points_data


def parse_and_create_points(
    content: str,
    filename: str,
    file_id: str,
    metadata: Dict = None
) -> Tuple[List[Dict], Dict, Dict]:
    """
    Complete pipeline: parse document → create embeddings → return points

    Args:
        content: Full document text
        filename: Original filename
        file_id: Unique file identifier
        metadata: Additional metadata

    Returns:
        Tuple of (points_data, tree_structure, stats)
    """
    # Parse document structure
    tree, flat_documents = parse_document_structure(content)

    # Create points with embeddings
    points_data = create_hierarchical_points(
        flat_documents, filename, file_id, metadata)

    # Calculate stats
    stats = {
        "content_length": len(content),
        "num_sections": len(flat_documents),
        "structure": "hierarchical",
        "max_level": max([doc["level"] for doc in flat_documents]) if flat_documents else 0,
        "file_id": file_id
    }

    # Add level distribution
    level_counts = {}
    for doc in flat_documents:
        level = doc["level"]
        level_counts[level] = level_counts.get(level, 0) + 1

    stats["level_distribution"] = level_counts

    logging.info(f"✅ Document parsed: {len(flat_documents)} sections across {
                 stats['max_level']} levels")

    return points_data, tree, stats


# ===== Example usage and testing =====

def test_parser():
    """Test the document parser with sample content"""
    sample_content = """
1. Giới thiệu chung
Đây là nội dung phần giới thiệu chung.
Bao gồm nhiều dòng text.

1.1. Mục tiêu
Nội dung về mục tiêu của tài liệu.

1.1.1. Mục tiêu ngắn hạn
Chi tiết về mục tiêu ngắn hạn.

1.1.2. Mục tiêu dài hạn
Chi tiết về mục tiêu dài hạn.

1.2. Phạm vi
Nội dung về phạm vi áp dụng.

2. Nội dung chính
Phần nội dung chính của tài liệu.

2.1. Chương trình đào tạo
Mô tả chi tiết chương trình.

2.1.1. Khối kiến thức cơ bản
Nội dung khối cơ bản.

2.1.2. Khối kiến thức chuyên ngành
Nội dung khối chuyên ngành.

2.2. Phương pháp giảng dạy
Các phương pháp được áp dụng.

3. Kết luận
Phần kết luận của tài liệu.
"""

    tree, flat_docs = parse_document_structure(sample_content)

    print("\n=== TREE STRUCTURE ===")
    import json
    print(json.dumps(tree, indent=2, ensure_ascii=False))

    print("\n=== FLAT DOCUMENTS ===")
    for doc in flat_docs:
        print(f"\nSection {doc['section']} (Level {
              doc['level']}): {doc['title']}")
        print(f"  Parent: {doc['parent']}")
        print(f"  Path: {doc['path']}")
        print(f"  Content length: {len(doc['content'])} chars")
        print(f"  UUID: {doc['uuid']}")


if __name__ == "__main__":
    test_parser()
