from flask import Blueprint, request, jsonify, session
from werkzeug.utils import secure_filename
from services.config_service import config
from services.knowledge_service import insert_from_url
from services.crawl_service import crawl_sitemap_and_insert, crawl_product_insert
from services.file_service import (
    is_allowed_file, 
    validate_file_size, 
    process_file_for_qdrant,
    get_file_stats,
    ALLOWED_EXTENSIONS,
    MIN_CHUNK_SIZE,
    MAX_CHUNK_SIZE,
    DEFAULT_CHUNK_SIZE
)
from services.vector_service import EMBEDDING_DIMENSION
from services.scaler_service import ScalerService
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    PointVectors,
    PayloadSchemaType,
    Filter,
    FieldCondition,
    MatchValue,
    FilterSelector,
)
from sqlalchemy import func
from datetime import datetime
import logging
import os
import random
import tempfile
import re
import time
import uuid
from database import AdminUser, ChatSessionFeedback, SessionLocal, UnansweredQuestion, vn_timezone

logging.basicConfig(level=logging.INFO)

admin_bp = Blueprint('admin', __name__)
scaler_service = None


@admin_bp.before_request
def require_admin():
    # Browser CORS preflight requests do not include the authenticated session.
    # Flask-CORS will answer OPTIONS; authorization is enforced on the real request.
    if request.method == 'OPTIONS':
        return None

    user_id = session.get('admin_user_id')
    if not user_id:
        return jsonify({'success': False, 'error': 'Admin authentication required.'}), 403
    if session.get('admin_role') == 'admin':
        return None

    # Refresh the role for sessions created before the role was stored in Flask session.
    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter_by(id=user_id, is_active=True, role='admin').first()
        if user is None:
            return jsonify({'success': False, 'error': 'Admin authentication required.'}), 403
        session['admin_role'] = user.role
    finally:
        db.close()

# Initialize Qdrant client with extended timeout
qdrant_client = QdrantClient(
    url=config['url'], 
    api_key=config['api_key'],
    timeout=120  # 120 seconds timeout for large batches
)
collection_name = config['collection_name']
logging.info(f"Initialized Qdrant client with collection: {collection_name}")

def get_optimal_batch_size(total_points: int) -> int:
    """
    Calculate optimal batch size based on number of points
    Cloud Qdrant can handle larger batches efficiently
    
    Args:
        total_points: Total number of points to upload
    
    Returns:
        Optimal batch size
    """
    if total_points <= 50:
        return total_points  # Single batch for small uploads
    elif total_points <= 200:
        return 100  # 2 batches for medium uploads
    else:
        return 150  # Larger batches for big files


# Batch upsert configuration (dynamic - will be calculated per upload)
BATCH_SIZE = 50  # Default, will be overridden by get_optimal_batch_size()


def _error_response(message: str, status_code: int = 400):
    return jsonify({
        "success": False,
        "error": message
    }), status_code


def _to_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _get_scaler_service() -> ScalerService:
    global scaler_service
    if scaler_service is None:
        scaler_service = ScalerService()
    return scaler_service


def _to_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if value is None:
        return default
    return bool(value)


def _normalize_rating(value, default: int) -> int:
    rating = _to_int(value, default)
    if rating < 1 or rating > 5:
        raise ValueError('rating must be between 1 and 5')
    return rating


def _feedback_to_dict(item: ChatSessionFeedback) -> dict:
    avg_values = [
        item.response_time_rating,
        item.accuracy_rating,
        item.reliability_rating,
        item.helpfulness_rating,
    ]
    overall_rating = round(sum(avg_values) / len(avg_values), 2) if avg_values else None

    return {
        'id': item.id,
        'feedback_session_id': item.feedback_session_id,
        'assistant_response_count': item.assistant_response_count,
        'response_time_rating': item.response_time_rating,
        'accuracy_rating': item.accuracy_rating,
        'reliability_rating': item.reliability_rating,
        'helpfulness_rating': item.helpfulness_rating,
        'overall_rating': overall_rating,
        'comment': item.comment,
        'submitted_at': item.submitted_at.isoformat() if item.submitted_at else None,
    }


def _ensure_collection_exists(target_collection: str, points_data: list = None):
    """Ensure the target collection exists and required payload indexes are created."""
    collections = qdrant_client.get_collections()
    collection_exists = any(c.name == target_collection for c in collections.collections)

    if not collection_exists:
        if not points_data:
            logging.error(f"❌ Cannot create collection '{target_collection}' without points_data (for vector size)")
            return
            
        logging.info(f"📦 Collection '{target_collection}' not found, creating...")
        vector_size = len(points_data[0]['vector'])
        qdrant_client.create_collection(
            collection_name=target_collection,
            vectors_config=VectorParams(
                size=vector_size,
                distance=Distance.COSINE
            )
        )
        logging.info(f"✓ Created collection '{target_collection}' with vector_size={vector_size}")

    # Ensure payload indexes exist (even for existing collections)
    # create_payload_index is NOT idempotent in all SDK versions, so we catch errors.
    fields_to_index = [
        ("file_id", PayloadSchemaType.KEYWORD),
        ("filename", PayloadSchemaType.KEYWORD),
        ("original_filename", PayloadSchemaType.KEYWORD),
        ("created_at", PayloadSchemaType.DATETIME),
        ("embedding_model", PayloadSchemaType.KEYWORD),
        ("tags", PayloadSchemaType.KEYWORD),
        ("chunk_index", PayloadSchemaType.INTEGER),
        ("section", PayloadSchemaType.KEYWORD),
        ("section_id", PayloadSchemaType.KEYWORD),
        ("parent_section_id", PayloadSchemaType.KEYWORD),
        ("program", PayloadSchemaType.KEYWORD),
        ("cohort", PayloadSchemaType.KEYWORD),
        ("curriculum_year", PayloadSchemaType.INTEGER),
        ("issued_year", PayloadSchemaType.INTEGER)
    ]
    
    for field_name, schema_type in fields_to_index:
        try:
            qdrant_client.create_payload_index(
                collection_name=target_collection,
                field_name=field_name,
                field_schema=schema_type,
                wait=True  # Ensure index is created before returning
            )
            logging.info(f"✅ Payload index created for: {field_name}")
        except Exception as idx_error:
            error_str = str(idx_error).lower()
            if "already exists" in error_str:
                logging.debug(f"  (Index for {field_name} already exists)")
            else:
                # Log the FULL error for debugging
                logging.error(f"❌ FAILED to create index for '{field_name}': {str(idx_error)}")

# xóa trùng node field khi upload tài liệu
def _delete_duplicate_file_points(target_collection: str, filename: str) -> int:
    """Delete points of a previously uploaded file with the same filename."""
    duplicate_filter = Filter(
        must=[FieldCondition(key="filename", match=MatchValue(value=filename))]
    )

    existing = qdrant_client.count(
        collection_name=target_collection,
        count_filter=duplicate_filter,
        exact=True,
    )
    old_count = existing.count
    if old_count == 0:
        return 0

    qdrant_client.delete(
        collection_name=target_collection,
        points_selector=FilterSelector(filter=duplicate_filter),
        wait=True,
    )
    logging.info(f"Removed {old_count} existing points for duplicated file '{filename}'")
    return old_count


def _upsert_points_in_batches(target_collection: str, points_data: list, batch_size: int):
    """Upsert points in batches with retry and exponential backoff."""
    total_points = len(points_data)
    num_batches = (total_points + batch_size - 1) // batch_size
    logging.info(f"📤 Upserting {total_points} points in {num_batches} batch(es) (batch_size={batch_size})")

    for batch_idx in range(num_batches):
        start_idx = batch_idx * batch_size
        end_idx = min(start_idx + batch_size, total_points)
        batch_data = points_data[start_idx:end_idx]

        points = [
            PointStruct(
                id=point['id'],
                vector=point['vector'],
                payload=point['payload']
            )
            for point in batch_data
        ]

        max_retries = 3
        for attempt in range(max_retries):
            try:
                qdrant_client.upsert(
                    collection_name=target_collection,
                    points=points,
                    wait=True
                )
                logging.info(f"  ✓ Batch {batch_idx + 1}/{num_batches}: uploaded {len(points)} points")
                break
            except Exception as retry_error:
                if attempt < max_retries - 1:
                    logging.warning(f"  ⚠️ Retry {attempt + 1}/{max_retries} for batch {batch_idx + 1}: {str(retry_error)}")
                    time.sleep(2 ** attempt)
                else:
                    raise

    return total_points, num_batches


def _extract_payload_text(payload: dict) -> str:
    """Read content from both legacy and current payload schemas."""
    if not isinstance(payload, dict):
        return ""
    return payload.get("text") or payload.get("content") or payload.get("body") or ""


def _tokenize(text: str):
    return set(re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE))


def _keyword_overlap_score(query: str, text: str) -> float:
    query_terms = _tokenize(query)
    text_terms = _tokenize(text)
    if not query_terms or not text_terms:
        return 0.0
    return len(query_terms.intersection(text_terms)) / max(1, len(query_terms))


def _to_debug_item(hit, normalized_query: str, min_dense_score: float) -> dict:
    payload = hit.payload or {}
    text = _extract_payload_text(payload)
    dense_score = float(getattr(hit, "score", 0.0) or 0.0)
    lexical_score = _keyword_overlap_score(normalized_query, text)
    final_score = (0.75 * dense_score) + (0.25 * lexical_score)
    passed_threshold = dense_score >= min_dense_score

    preview = text.replace("\n", " ").strip()
    preview = preview[:500] + ("..." if len(preview) > 500 else "")

    return {
        "id": str(hit.id),
        "score": round(final_score, 6),
        "dense_score": round(dense_score, 6),
        "lexical_score": round(lexical_score, 6),
        "final_score": round(final_score, 6),
        "passed_dense_threshold": passed_threshold,
        "payload": payload,
        "debug": {
            "title": payload.get("title") or payload.get("filename") or "N/A",
            "source": payload.get("filename") or payload.get("url") or "unknown",
            "section": payload.get("section") or payload.get("path") or "",
            "preview": preview,
            "text_length": len(text)
        }
    }

@admin_bp.route('/collections', methods=['GET'])
def list_collections():
    """List all collections in Qdrant"""
    try:
        collections = qdrant_client.get_collections()
        return jsonify({
            "collections": [c.name for c in collections.collections]
        }), 200
    except Exception as e:
        logging.error(f"Error listing collections: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/collections/<collection_name>/info', methods=['GET'])
def collection_info(collection_name):
    """Get information about a specific collection"""
    try:
        info = qdrant_client.get_collection(collection_name)
        return jsonify({
            "name": collection_name,
            "vectors_count": getattr(info, 'vectors_count', info.points_count),
            "points_count": info.points_count,
            "status": info.status
        }), 200
    except Exception as e:
        logging.error(f"Error getting collection info: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/collections/create', methods=['POST'])
def create_collection():
    """Create a new collection"""
    data = request.get_json()
    name = data.get('name')
    vector_size = data.get('vector_size', EMBEDDING_DIMENSION)
    
    if not name:
        return jsonify({"error": "Collection name is required"}), 400
    
    try:
        qdrant_client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
        )
        return jsonify({"message": f"Collection '{name}' created successfully"}), 201
    except Exception as e:
        logging.error(f"Error creating collection: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/insert-url', methods=['POST'])
@admin_bp.route('/insert-url', methods=['POST'])
def insert_url():
    """Insert data from a URL into Qdrant"""
    data = request.get_json() or {}
    url = data.get('url')
    title = data.get('title', '')
    query_selector = data.get('query_selector', '.content')
    target_collection = collection_name

    if data.get('collection') not in (None, '', collection_name):
        logging.warning("Ignoring request collection override; using configured collection")
    
    if not url:
        return jsonify({"error": "URL is required"}), 400
    
    try:
        success = insert_from_url(url, qdrant_client, target_collection, query_selector, title)
        if success:
            return jsonify({
                "message": f"Data from '{url}' inserted successfully",
                "url": url,
                "collection": target_collection
            }), 200
        else:
            return jsonify({"error": "Failed to insert data"}), 500
    except Exception as e:
        logging.error(f"Error inserting data: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/crawl-sitemap', methods=['POST'])
@admin_bp.route('/crawl-sitemap', methods=['POST'])
def crawl_sitemap():
    """Crawl and insert data from sitemap"""
    data = request.get_json() or {}
    sitemap_url = data.get('sitemap_url')
    target_collection = collection_name

    if data.get('collection') not in (None, '', collection_name):
        logging.warning("Ignoring request collection override; using configured collection")
    
    if not sitemap_url:
        return jsonify({"error": "Sitemap URL is required"}), 400
    
    try:
        # Run crawl in background (consider using Celery for production)
        crawl_sitemap_and_insert(sitemap_url, qdrant_client, target_collection)
        return jsonify({
            "message": "Sitemap crawl started",
            "sitemap_url": sitemap_url,
            "collection": target_collection
        }), 202  # Accepted
    except Exception as e:
        logging.error(f"Error crawling sitemap: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/crawl-product', methods=['POST'])
@admin_bp.route('/crawl-product', methods=['POST'])
def crawl_product():
    """Crawl and insert data from a product URL"""
    data = request.get_json() or {}
    product_url = data.get('product_url')
    target_collection = collection_name

    if data.get('collection') not in (None, '', collection_name):
        logging.warning("Ignoring request collection override; using configured collection")
    
    if not product_url:
        return jsonify({"error": "Product URL is required"}), 400
    
    try:
        crawl_product_insert(product_url, qdrant_client, target_collection)
        return jsonify({
            "message": "Product data inserted successfully",
            "product_url": product_url,
            "collection": target_collection
        }), 200
    except Exception as e:
        logging.error(f"Error crawling product: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/search', methods=['POST'])
@admin_bp.route('/search', methods=['POST'])
def search_data():
    """Search data in Qdrant collection"""
    data = request.get_json() or {}
    query = (data.get('query') or '').strip()
    limit = _to_int(data.get('limit', 10), 10)
    limit = max(1, min(limit, 100))
    raw_limit = _to_int(data.get('raw_limit', max(20, limit)), max(20, limit))
    raw_limit = max(limit, min(raw_limit, 200))
    min_dense_score = _to_float(data.get('min_dense_score', 0.15), 0.15)
    debug_mode = _to_bool(data.get('debug', False), False)
    target_collection = collection_name
    if data.get('collection') not in (None, '', collection_name):
        logging.warning("Ignoring request collection override; using configured collection")
    logging.info(f"🔍 Search request: query='{query}', limit={limit}, raw_limit={raw_limit}, min_dense_score={min_dense_score}, collection='{target_collection}', debug={debug_mode}")
    if not query:
        return jsonify({"error": "Query is required"}), 400
    
    try:
        from services.vector_service import convert_to_vector
        normalized_query = query.lower().strip()
        query_vector = convert_to_vector(normalized_query)

        search_response = qdrant_client.query_points(
            collection_name=target_collection,
            query=query_vector.tolist(),
            limit=raw_limit
        )
        results = search_response.points if hasattr(search_response, "points") else search_response

        debug_items = [_to_debug_item(r, normalized_query, min_dense_score) for r in results]

        filtered_items = [item for item in debug_items if item["passed_dense_threshold"]]
        filtered_items.sort(key=lambda item: item["final_score"], reverse=True)
        top_items = filtered_items[:limit]
        logging.info(f"Search query: '{query}' | raw hits: {len(results)} | after dense threshold: {len(filtered_items)} | returned: {len(top_items)}")
        response = {
            "results": top_items,
            "count": len(top_items)
        }

        if debug_mode:
            response["debug"] = {
                "query": query,
                "normalized_query": normalized_query,
                "parameters": {
                    "collection": target_collection,
                    "raw_limit": raw_limit,
                    "rerank_limit": limit,
                    "min_dense_score": min_dense_score,
                    "rank_formula": "0.75 * dense + 0.25 * lexical"
                },
                "counts": {
                    "raw_hits": len(debug_items),
                    "after_dense_threshold": len(filtered_items),
                    "returned": len(top_items)
                },
                "raw_hits": debug_items,
                "dropped_hits": [item for item in debug_items if not item["passed_dense_threshold"]]
            }

        return jsonify(response), 200
    except Exception as e:
        logging.error(f"Error searching data: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/delete/<point_id>', methods=['DELETE'])
@admin_bp.route('/delete/<point_id>', methods=['DELETE'])
def delete_point(point_id):
    """Delete a specific point from collection"""
    target_collection = collection_name
    requested_collection = request.args.get('collection')
    if requested_collection not in (None, '', collection_name):
        logging.warning("Ignoring query collection override; using configured collection")
    
    try:
        qdrant_point_id = int(point_id) if point_id.isdigit() else point_id
        qdrant_client.delete(
            collection_name=target_collection,
            points_selector=[qdrant_point_id]
        )
        return jsonify({
            "message": f"Point {point_id} deleted successfully",
            "collection": target_collection
        }), 200
    except Exception as e:
        logging.error(f"Error deleting point: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/clear', methods=['DELETE'])
@admin_bp.route('/clear', methods=['DELETE'])
def clear_collection():
    """Clear all data from collection"""
    target_collection = collection_name
    requested_collection = request.args.get('collection')
    if requested_collection not in (None, '', collection_name):
        logging.warning("Ignoring query collection override; using configured collection")
    
    try:
        # Delete and recreate collection
        qdrant_client.delete_collection(collection_name=target_collection)
        qdrant_client.create_collection(
            collection_name=target_collection,
            vectors_config=VectorParams(size=1536, distance=Distance.COSINE)
        )
        return jsonify({
            "message": f"Collection '{target_collection}' cleared successfully"
        }), 200
    except Exception as e:
        logging.error(f"Error clearing collection: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/stats', methods=['GET'])
@admin_bp.route('/statistics', methods=['GET'])
def get_stats():
    """Get statistics about Qdrant data"""
    try:
        info = qdrant_client.get_collection(collection_name)
        
        # Handle different vector config structures
        vectors_config = info.config.params.vectors
        if isinstance(vectors_config, dict):
            # If vectors is a dict, it might be named vectors
            vector_size = list(vectors_config.values())[0].size if vectors_config else 1536
            distance = list(vectors_config.values())[0].distance if vectors_config else "Cosine"
        else:
            # If vectors is an object with size and distance attributes
            vector_size = getattr(vectors_config, 'size', 1536)
            distance = getattr(vectors_config, 'distance', 'Cosine')
        
        return jsonify({
            "collection": collection_name,
            "points_count": info.points_count,
            "vectors_count": getattr(info, 'vectors_count', info.points_count),
            "status": info.status,
            "config": {
                "vector_size": vector_size,
                "distance": str(distance)
            }
        }), 200
    except Exception as e:
        logging.error(f"Error getting stats: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/upload-file', methods=['POST'])
@admin_bp.route('/upload-file', methods=['POST'])
def upload_file():
    """
    
    Request (multipart/form-data):
        - file: File object (REQUIRED)
        - title: Optional title (default: filename)
        - collection: Optional target collection (default: configured collection)
        - tags: Optional tags (comma-separated)
        - chunk_size: Optional chunk size 100-5000 (default: 500)
    
    Response:
        {
            "success": true,
            "message": "File uploaded and processed successfully",
            "file_id": "uuid",
            "filename": "document.pdf",
            "collection": "MyChatbotCollection",
            "processing_stats": {
                "content_length": 50000,
                "num_chunks": 100,
                "chunk_size_used": 500,
                "avg_chunk_size": 485.5
            },
            "file_stats": {
                "size": 123456,
                "size_mb": 0.12,
                "extension": ".pdf"
            },
            "upsert_stats": {
                "total_points": 100,
                "batches": 1,
                "batch_size": 50
            }
        }
    """
    temp_file = None
    
    try:
        logging.info("📥 Received file upload request")
        
        # ===== 1. VALIDATE REQUEST =====
        if 'file' not in request.files:
            return _error_response("No file provided in request", 400)
        
        file = request.files['file']
        
        if not file or file.filename == '':
            return _error_response("No file selected", 400)
        
        # Secure filename
        filename = secure_filename(file.filename)
        if not filename:
            return _error_response("Invalid filename", 400)
        
        # Validate file extension
        file_extension = os.path.splitext(filename)[1].lower()
        if not is_allowed_file(filename):
            return _error_response(
                f"File type '{file_extension}' not allowed. Supported: {', '.join(ALLOWED_EXTENSIONS)}",
                400
            )
        
        # Validate file size
        if not validate_file_size(file):
            return _error_response("File too large. Maximum size: 10MB", 400)
        
        # ===== 2. GET AND VALIDATE PARAMETERS =====
        title = request.form.get('title', '').strip()
        target_collection = request.form.get('collection', '').strip() or collection_name
        tags = request.form.get('tags', '').strip()
        parsing_mode = request.form.get('parsing_mode', 'chunk').strip()  # 'chunk', 'structured', or 'full'
        document_metadata = {}
        program = request.form.get('program', '').strip().upper()
        if program:
            if program not in ('CNTT', 'ATTT', 'KHDL', 'TTNT'):
                return _error_response('Invalid program', 400)
            document_metadata['program'] = program
        cohort = request.form.get('cohort', '').strip().upper().replace(' ', '')
        if cohort:
            if not re.fullmatch(r'K\d{1,2}', cohort):
                return _error_response('Khóa phải bắt đầu bằng K, theo sau là 1 hoặc 2 chữ số', 400)
            document_metadata['cohort'] = cohort
        year = request.form.get('curriculum_year', '').strip()
        if year:
            if not year.isdigit() or not 1900 <= int(year) <= 2100:
                return _error_response('Invalid curriculum year', 400)
            document_metadata['curriculum_year'] = int(year)
        issued_date = request.form.get('issued_date', '').strip()
        if issued_date:
            try:
                parsed_date = datetime.strptime(issued_date, '%Y-%m-%d')
            except ValueError:
                return _error_response('Invalid issued date', 400)
            document_metadata['issued_date'] = issued_date
            document_metadata['issued_year'] = parsed_date.year
        version = request.form.get('version', '').strip()
        if version:
            document_metadata['version'] = version[:100]
        
        # Validate parsing_mode
        if parsing_mode not in ['chunk', 'structured', 'full']:
            return _error_response("parsing_mode must be 'chunk', 'structured', or 'full'", 400)

        # Validate and parse chunk_size (only used in chunk mode)
        try:
            chunk_size = int(request.form.get('chunk_size', DEFAULT_CHUNK_SIZE))
            if chunk_size < MIN_CHUNK_SIZE or chunk_size > MAX_CHUNK_SIZE:
                return _error_response(
                    f"chunk_size must be between {MIN_CHUNK_SIZE} and {MAX_CHUNK_SIZE}",
                    400
                )
        except ValueError:
            return _error_response("chunk_size must be a valid integer", 400)
        
        logging.info(f"✓ Validated: {filename} ({file_extension}), mode={parsing_mode}, chunk_size={chunk_size}, collection={target_collection}")
        
        # ===== 3. SAVE TO TEMPFILE (NO NAME CONFLICTS) =====
        # Use NamedTemporaryFile to avoid filename conflicts
        temp_file = tempfile.NamedTemporaryFile(
            delete=False,
            suffix=file_extension,
            prefix='upload_'
        )
        
        file.save(temp_file.name)
        temp_file.close()
        
        logging.info(f"✓ Saved to temp file: {temp_file.name}")
        
        # Get file stats
        file_stats = get_file_stats(temp_file.name)
        
        # ===== 4. PREPARE METADATA =====
        metadata = {
            **document_metadata,
            "title": title or filename,
            "source": "file_upload",
            "original_filename": filename
        }
        
        if tags:
            metadata['tags'] = [tag.strip() for tag in tags.split(',') if tag.strip()]
        
        # ===== 5. PROCESS FILE (READ + CHUNK + EMBED) =====
        try:
            points_data, file_id, processing_stats, tree_structure = process_file_for_qdrant(
                temp_file.name,
                filename,
                chunk_size=chunk_size,
                metadata=metadata,
                parsing_mode=parsing_mode
            )
        except ValueError as ve:
            # Specific file processing errors (from file_service)
            return jsonify({
                "success": False,
                "error": str(ve),
                "filename": filename
            }), 400
        
        if not points_data:
            return _error_response("No data extracted from file", 400)
        
        logging.info(f"✓ File processed: {len(points_data)} points ready")
        
        # ===== 6. ENSURE COLLECTION EXISTS =====
        try:
            _ensure_collection_exists(target_collection, points_data)
        except Exception:
            logging.exception("Failed to ensure target collection exists")
            return _error_response("Failed to prepare collection for upload", 500)

        # ===== 6.5 REMOVE DUPLICATE POINTS (SAME FILENAME) =====
        try:
            duplicates_removed = _delete_duplicate_file_points(target_collection, filename)
        except Exception:
            logging.exception("Failed to remove duplicate points before upload")
            return _error_response("Failed to clean up duplicated data in Qdrant", 500)
        
        # ===== 7. BATCH UPSERT TO QDRANT =====
        total_points = len(points_data)

        # Calculate optimal batch size dynamically
        batch_size = get_optimal_batch_size(total_points)

        try:
            _, num_batches = _upsert_points_in_batches(target_collection, points_data, batch_size)
        except Exception:
            logging.exception("Failed to upsert points to Qdrant")
            return _error_response("Failed to insert data into Qdrant", 500)
        
        # ===== 8. SUCCESS RESPONSE =====
        logging.info(f"✅ SUCCESS: {filename} → {total_points} points in '{target_collection}'")
        
        response_data = {
            "success": True,
            "message": "File uploaded and processed successfully",
            "file_id": file_id,
            "filename": filename,
            "collection": target_collection,
            "parsing_mode": parsing_mode,
            "processing_stats": processing_stats,
            "file_stats": file_stats,
            "upsert_stats": {
                "total_points": total_points,
                "batches": num_batches,
                "batch_size": batch_size,  # Use dynamic batch_size
                "duplicates_removed": duplicates_removed
            }
        }
        
        # Add tree structure if structured mode
        if parsing_mode == 'structured' and tree_structure:
            response_data["tree_structure"] = tree_structure
        
        return jsonify(response_data), 200
    
    
    except ValueError as ve:
        logging.error(f"❌ Validation error: {str(ve)}")
        return _error_response(str(ve), 400)
    
    except Exception:
        logging.exception("❌ Unexpected error in upload_file")
        return _error_response("Internal server error", 500)
    
    finally:
        # ===== 9. CLEANUP TEMPFILE =====
        if temp_file and os.path.exists(temp_file.name):
            try:
                os.remove(temp_file.name)
                logging.info(f"🧹 Cleaned up temp file: {temp_file.name}")
            except Exception as e:
                logging.warning(f"Failed to cleanup temp file: {str(e)}")

@admin_bp.route('/data/upload-file/info', methods=['GET'])
def upload_file_info():
    """Get API documentation for file upload endpoint"""
    return jsonify({
        "endpoint": "/api/admin/data/upload-file",
        "method": "POST",
        "content_type": "multipart/form-data",
        "features": [
            "Full content extraction (no truncation)",
            "Dynamic chunk size from user request",
            "Batch upsert for large files (300 points/batch)",
            "Auto-create collection if not exists",
            "Tempfile usage (no name conflicts)",
            "Comprehensive error messages",
            "Detailed response statistics"
        ],
        "supported_formats": list(ALLOWED_EXTENSIONS),
        "max_file_size_mb": 10,
        "parameters": {
            "file": "File object (REQUIRED)",
            "title": "Optional title (default: filename)",
            "collection": f"Ignored; server always uses configured collection: {collection_name}",
            "tags": "Optional tags, comma-separated",
            "chunk_size": f"Optional chunk size: {MIN_CHUNK_SIZE}-{MAX_CHUNK_SIZE} chars (default: {DEFAULT_CHUNK_SIZE})"
        },
        "example_request": {
            "file": "document.pdf",
            "title": "My Document",
            "tags": "tag1, tag2",
            "chunk_size": 1000,
            "collection": collection_name
        },
        "example_response": {
            "success": True,
            "message": "File uploaded and processed successfully",
            "file_id": "550e8400-e29b-41d4-a716-446655440000",
            "filename": "document.pdf",
            "collection": collection_name,
            "processing_stats": {
                "content_length": 50000,
                "num_chunks": 50,
                "chunk_size_used": 1000,
                "avg_chunk_size": 985.5
            },
            "file_stats": {
                "size": 245678,
                "size_mb": 0.23,
                "extension": ".pdf"
            },
            "upsert_stats": {
                "total_points": 50,
                "batches": 1,
                "batch_size": 300
            }
        }
    }), 200

@admin_bp.route('/documents', methods=['GET'])
def list_documents():
    """List unique uploads in the collection"""
    try:
        # Use scroll to get points (up to 10000)
        # We need file_id to identify unique uploads properly
        results, _ = qdrant_client.scroll(
            collection_name=collection_name,
            limit=10000,
            with_payload=[
                "file_id", "filename", "original_filename", "title", "created_at", "file_type",
                "program", "cohort", "curriculum_year", "issued_date", "version", "tags",
            ],
            with_vectors=False
        )
        
        documents = {}
        for r in results:
            payload = r.payload
            # Try file_id first, then fallback to filename
            file_id = payload.get("file_id") or payload.get("filename")
            
            if file_id and file_id not in documents:
                fname = payload.get("original_filename") or payload.get("filename") or "Unknown"
                file_type = payload.get("file_type", "")
                
                # For structured documents, title field contains section content (table rows)
                # Use filename as display title instead
                if file_type == "structured_document":
                    display_title = fname
                else:
                    display_title = payload.get("title", fname)
                
                documents[file_id] = {
                    "file_id": file_id,
                    "filename": fname,
                    "title": display_title,
                    "created_at": payload.get("created_at"),
                    "program": payload.get("program"),
                    "cohort": payload.get("cohort"),
                    "curriculum_year": payload.get("curriculum_year"),
                    "issued_date": payload.get("issued_date"),
                    "version": payload.get("version"),
                    "tags": payload.get("tags") or [],
                }
        
        return jsonify({
            "documents": list(documents.values()),
            "count": len(documents)
        }), 200
    except Exception as e:
        logging.error(f"Error listing documents: {str(e)}")
        return jsonify({"error": str(e)}), 500


@admin_bp.route('/documents/<path:file_id>/nodes', methods=['GET'])
def list_document_nodes(file_id):
    """Return the indexed nodes belonging to one document for admin inspection."""
    try:
        document_filter = Filter(should=[
            FieldCondition(key="file_id", match=MatchValue(value=file_id)),
            FieldCondition(key="filename", match=MatchValue(value=file_id)),
        ])
        points, _ = qdrant_client.scroll(
            collection_name=collection_name,
            scroll_filter=document_filter,
            limit=10000,
            with_payload=True,
            with_vectors=False,
        )
        nodes = []
        for index, point in enumerate(points):
            payload = point.payload or {}
            nodes.append({
                "id": str(point.id),
                "index": payload.get("chunk_index", index),
                "title": payload.get("title") or payload.get("section") or f"Node {index + 1}",
                "content": _extract_payload_text(payload),
                "payload": payload,
            })
        nodes.sort(key=lambda item: (item["index"] if isinstance(item["index"], int) else 0, item["id"]))
        return jsonify({"file_id": file_id, "nodes": nodes, "count": len(nodes)}), 200
    except Exception as e:
        logging.error(f"Error listing nodes for document {file_id}: {str(e)}")
        return jsonify({"error": str(e)}), 500


@admin_bp.route('/documents/<path:file_id>/nodes', methods=['POST'])
def create_document_node(file_id):
    """Create and embed a new node under an existing document."""
    data = request.get_json(silent=True) or {}
    title = str(data.get('title') or '').strip()
    content = str(data.get('content') or '').strip()
    if not content:
        return jsonify({'error': 'Nội dung node không được để trống'}), 400

    try:
        document_filter = Filter(should=[
            FieldCondition(key="file_id", match=MatchValue(value=file_id)),
            FieldCondition(key="filename", match=MatchValue(value=file_id)),
        ])
        existing_nodes, _ = qdrant_client.scroll(
            collection_name=collection_name,
            scroll_filter=document_filter,
            limit=10000,
            with_payload=True,
            with_vectors=False,
        )
        if not existing_nodes:
            return jsonify({'error': 'Không tìm thấy tài liệu'}), 404

        source_payload = dict(existing_nodes[0].payload or {})
        chunk_indexes = [
            point.payload.get('chunk_index') for point in existing_nodes
            if isinstance((point.payload or {}).get('chunk_index'), int)
        ]
        chunk_index = max(chunk_indexes, default=-1) + 1
        point_id = str(uuid.uuid4())
        source_payload.update({
            'file_id': file_id,
            'chunk_index': chunk_index,
            'title': title or f'Node {chunk_index + 1}',
            'text': content,
            'node_created_at': datetime.now(vn_timezone).isoformat(),
        })
        source_payload.pop('content', None)
        source_payload.pop('body', None)

        from services.vector_service import convert_to_vector
        qdrant_client.upsert(
            collection_name=collection_name,
            points=[PointStruct(
                id=point_id,
                vector=convert_to_vector(content).tolist(),
                payload=source_payload,
            )],
            wait=True,
        )
        return jsonify({
            'message': 'Node đã được tạo',
            'node': {
                'id': point_id,
                'index': chunk_index,
                'title': source_payload['title'],
                'content': content,
                'payload': source_payload,
            },
        }), 201
    except Exception as e:
        logging.error(f"Error creating node in document {file_id}: {str(e)}")
        return jsonify({'error': str(e)}), 500


@admin_bp.route('/documents/<path:file_id>/nodes/<point_id>', methods=['PUT'])
def update_document_node(file_id, point_id):
    """Update editable metadata/content for one indexed node."""
    data = request.get_json(silent=True) or {}
    payload = {}
    if 'title' in data:
        payload['title'] = str(data.get('title') or '').strip()
    if 'content' in data:
        payload['text'] = str(data.get('content') or '')
    if not payload:
        return jsonify({'error': 'Cần có title hoặc content để cập nhật'}), 400
    try:
        qdrant_point_id = int(point_id) if point_id.isdigit() else point_id
        qdrant_client.set_payload(
            collection_name=collection_name,
            payload=payload,
            points=[qdrant_point_id],
            wait=True,
        )
        if 'content' in data:
            from services.vector_service import convert_to_vector
            qdrant_client.update_vectors(
                collection_name=collection_name,
                points=[PointVectors(id=qdrant_point_id, vector=convert_to_vector(payload['text']).tolist())],
                wait=True,
            )
        return jsonify({'message': 'Node đã được cập nhật', 'id': point_id}), 200
    except Exception as e:
        logging.error(f"Error updating node {point_id} in document {file_id}: {str(e)}")
        return jsonify({'error': str(e)}), 500

@admin_bp.route('/unanswered', methods=['GET'])
def list_unanswered():
    """List unanswered questions from DB"""
    db = SessionLocal()
    try:
        questions = db.query(UnansweredQuestion).order_by(UnansweredQuestion.timestamp.desc()).all()
        return jsonify([{
            "id": q.id,
            "question": q.question,
            "timestamp": q.timestamp.isoformat(),
            "is_meaningless": q.is_meaningless,
            "manual_answer": q.manual_answer,
            "is_resolved": q.is_resolved
        } for q in questions]), 200
    finally:
        db.close()

@admin_bp.route('/unanswered/<int:q_id>/resolve', methods=['POST'])
def resolve_question(q_id):
    """Mark a question as resolved with a manual answer"""
    data = request.get_json()
    manual_answer = data.get('answer')
    
    db = SessionLocal()
    try:
        question = db.query(UnansweredQuestion).filter(UnansweredQuestion.id == q_id).first()
        if not question:
            return jsonify({"error": "Question not found"}), 404
        
        question.manual_answer = manual_answer
        question.is_resolved = True
        db.commit()
        return jsonify({"message": "Question resolved"}), 200
    finally:
        db.close()

@admin_bp.route('/unanswered/<int:q_id>', methods=['DELETE'])
def delete_unanswered(q_id):
    """Delete an unanswered question"""
    db = SessionLocal()
    try:
        question = db.query(UnansweredQuestion).filter(UnansweredQuestion.id == q_id).first()
        if not question:
            return jsonify({"error": "Question not found"}), 404
        
        db.delete(question)
        db.commit()
        return jsonify({"message": "Question deleted"}), 200
    finally:
        db.close()


@admin_bp.route('/feedback', methods=['GET'])
def list_feedback():
    db = SessionLocal()
    limit = max(1, min(_to_int(request.args.get('limit'), 20), 200))
    offset = max(0, _to_int(request.args.get('offset'), 0))

    try:
        feedback_query = db.query(ChatSessionFeedback)
        total = feedback_query.count()
        feedback_items = (
            feedback_query
            .order_by(ChatSessionFeedback.submitted_at.desc(), ChatSessionFeedback.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        summary_row = db.query(
            func.count(ChatSessionFeedback.id),
            func.avg(ChatSessionFeedback.response_time_rating),
            func.avg(ChatSessionFeedback.accuracy_rating),
            func.avg(ChatSessionFeedback.reliability_rating),
            func.avg(ChatSessionFeedback.helpfulness_rating),
            func.max(ChatSessionFeedback.submitted_at),
        ).one()

        total_feedback, avg_response_time, avg_accuracy, avg_reliability, avg_helpfulness, latest_submitted_at = summary_row
        avg_values = [value for value in [avg_response_time, avg_accuracy, avg_reliability, avg_helpfulness] if value is not None]
        avg_overall = round(sum(avg_values) / len(avg_values), 2) if avg_values else None

        return jsonify({
            'items': [_feedback_to_dict(item) for item in feedback_items],
            'summary': {
                'total_feedback': int(total_feedback or 0),
                'avg_response_time_rating': round(avg_response_time, 2) if avg_response_time is not None else None,
                'avg_accuracy_rating': round(avg_accuracy, 2) if avg_accuracy is not None else None,
                'avg_reliability_rating': round(avg_reliability, 2) if avg_reliability is not None else None,
                'avg_helpfulness_rating': round(avg_helpfulness, 2) if avg_helpfulness is not None else None,
                'avg_overall_rating': avg_overall,
                'latest_submitted_at': latest_submitted_at.isoformat() if latest_submitted_at else None,
            },
            'pagination': {
                'limit': limit,
                'offset': offset,
                'total': total,
                'has_more': offset + limit < total,
            },
        }), 200
    except Exception as e:
        logging.error(f"Error listing feedback: {str(e)}")
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@admin_bp.route('/feedback/mock', methods=['POST'])
def create_mock_feedback():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()

    try:
        response_time_rating = _normalize_rating(data.get('response_time_rating'), random.randint(1, 5))
        accuracy_rating = _normalize_rating(data.get('accuracy_rating'), random.randint(1, 5))
        reliability_rating = _normalize_rating(data.get('reliability_rating'), random.randint(1, 5))
        helpfulness_rating = _normalize_rating(data.get('helpfulness_rating'), random.randint(1, 5))

        feedback = ChatSessionFeedback(
            feedback_session_id=(data.get('feedback_session_id') or uuid.uuid4().hex),
            assistant_response_count=max(5, _to_int(data.get('assistant_response_count'), random.randint(5, 12))),
            response_time_rating=response_time_rating,
            accuracy_rating=accuracy_rating,
            reliability_rating=reliability_rating,
            helpfulness_rating=helpfulness_rating,
            comment=(data.get('comment') or '').strip() or None,
            submitted_at=datetime.now(vn_timezone),
        )
        db.add(feedback)
        db.commit()
        db.refresh(feedback)

        return jsonify({
            'message': 'Mock feedback created',
            'item': _feedback_to_dict(feedback),
        }), 201
    except ValueError as e:
        db.rollback()
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        db.rollback()
        logging.error(f"Error creating mock feedback: {str(e)}")
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()

@admin_bp.route('/documents/<path:file_id>', methods=['DELETE'])
def delete_document(file_id):
    """Delete all nodes associated with a file_id (UUID) or filename"""
    try:
        from qdrant_client.models import Filter, FieldCondition, MatchValue
        
        # Ensure collection and indexes exist before searching/filtering
        _ensure_collection_exists(collection_name)
        
        # Filter matching nodes by file_id OR filename
        delete_filter = Filter(
            should=[
                FieldCondition(key="file_id", match=MatchValue(value=file_id)),
                FieldCondition(key="filename", match=MatchValue(value=file_id)),
                FieldCondition(key="original_filename", match=MatchValue(value=file_id))
            ]
        )
        
        qdrant_client.delete(
            collection_name=collection_name,
            points_selector=delete_filter
        )
        
        return jsonify({
            "message": f"Successfully deleted all nodes for: {file_id}",
            "id": file_id
        }), 200
    except Exception as e:
        logging.error(f"Error deleting document {file_id}: {str(e)}")
        return jsonify({"error": str(e)}), 500


@admin_bp.route('/scaler/snapshot', methods=['GET'])
def scaler_snapshot():
    service_name = request.args.get('service_name', '').strip()
    stack_name = request.args.get('stack_name', '').strip()

    if not service_name:
        return _error_response('service_name is required')

    try:
        snapshot = _get_scaler_service().get_replica_snapshot(service_name, stack_name or None)
        return jsonify({
            'success': True,
            'snapshot': snapshot,
        }), 200
    except ValueError as e:
        return _error_response(str(e), 400)
    except Exception as e:
        logging.error(f"Scaler snapshot error: {str(e)}")
        return _error_response(str(e), 500)


@admin_bp.route('/scaler/baseline', methods=['POST'])
def scaler_baseline():
    data = request.get_json(silent=True) or {}
    service_name = (data.get('service_name') or '').strip()
    stack_name = (data.get('stack_name') or '').strip()
    run_id = (data.get('run_id') or '').strip() or None
    artifact_dir = (data.get('artifact_dir') or '').strip() or None
    metadata = data.get('metadata') or {}

    if not service_name:
        return _error_response('service_name is required')

    try:
        baseline = _get_scaler_service().capture_baseline(
            service_name=service_name,
            stack_name=stack_name or None,
            run_id=run_id,
            artifact_dir=artifact_dir,
            metadata=metadata,
        )
        return jsonify({
            'success': True,
            'baseline': baseline,
        }), 200
    except ValueError as e:
        return _error_response(str(e), 400)
    except Exception as e:
        logging.error(f"Scaler baseline error: {str(e)}")
        return _error_response(str(e), 500)


@admin_bp.route('/scaler/verify-scale-out', methods=['POST'])
def scaler_verify_scale_out():
    data = request.get_json(silent=True) or {}
    service_name = (data.get('service_name') or '').strip()
    stack_name = (data.get('stack_name') or '').strip()
    run_id = (data.get('run_id') or '').strip() or None
    artifact_dir = (data.get('artifact_dir') or '').strip() or None
    baseline_replicas = _to_int(data.get('baseline_replicas'), None)
    expected_scale_out_replicas = _to_int(data.get('expected_scale_out_replicas'), None)
    wait_timeout = _to_float(data.get('wait_timeout'), 180.0)
    poll_interval = _to_float(data.get('poll_interval'), 5.0)

    if not service_name:
        return _error_response('service_name is required')

    try:
        verdict = _get_scaler_service().verify_scale_out(
            service_name=service_name,
            stack_name=stack_name or None,
            run_id=run_id,
            artifact_dir=artifact_dir,
            baseline_replicas=baseline_replicas,
            expected_scale_out_replicas=expected_scale_out_replicas,
            wait_timeout=wait_timeout,
            poll_interval=poll_interval,
        )
        status_code = 200 if verdict['verdict'] == 'PASS' else 409
        return jsonify({
            'success': verdict['verdict'] == 'PASS',
            'result': verdict,
        }), status_code
    except ValueError as e:
        return _error_response(str(e), 400)
    except Exception as e:
        logging.error(f"Scaler scale-out verification error: {str(e)}")
        return _error_response(str(e), 500)


@admin_bp.route('/scaler/verify-scale-in', methods=['POST'])
def scaler_verify_scale_in():
    data = request.get_json(silent=True) or {}
    service_name = (data.get('service_name') or '').strip()
    stack_name = (data.get('stack_name') or '').strip()
    run_id = (data.get('run_id') or '').strip() or None
    artifact_dir = (data.get('artifact_dir') or '').strip() or None
    baseline_replicas = _to_int(data.get('baseline_replicas'), None)
    expected_scale_in_replicas = _to_int(data.get('expected_scale_in_replicas'), None)
    wait_timeout = _to_float(data.get('wait_timeout'), 300.0)
    poll_interval = _to_float(data.get('poll_interval'), 5.0)

    if not service_name:
        return _error_response('service_name is required')

    try:
        verdict = _get_scaler_service().verify_scale_in(
            service_name=service_name,
            stack_name=stack_name or None,
            run_id=run_id,
            artifact_dir=artifact_dir,
            baseline_replicas=baseline_replicas,
            expected_scale_in_replicas=expected_scale_in_replicas,
            wait_timeout=wait_timeout,
            poll_interval=poll_interval,
        )
        status_code = 200 if verdict['verdict'] == 'PASS' else 409
        return jsonify({
            'success': verdict['verdict'] == 'PASS',
            'result': verdict,
        }), status_code
    except ValueError as e:
        return _error_response(str(e), 400)
    except Exception as e:
        logging.error(f"Scaler scale-in verification error: {str(e)}")
        return _error_response(str(e), 500)
