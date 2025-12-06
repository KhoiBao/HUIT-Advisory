from flask import Blueprint, request, jsonify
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
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, PayloadSchemaType
import logging
import os
import tempfile

logging.basicConfig(level=logging.INFO)

admin_bp = Blueprint('admin', __name__)

# Initialize Qdrant client with extended timeout
qdrant_client = QdrantClient(
    url=config['url'], 
    api_key=config['api_key'],
    timeout=120  # 120 seconds timeout for large batches
)
collection_name = config['collection_name']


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
            "vectors_count": info.vectors_count,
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
    vector_size = data.get('vector_size', 1536)  # Default for OpenAI embeddings
    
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
def insert_url():
    """Insert data from a URL into Qdrant"""
    data = request.get_json()
    url = data.get('url')
    title = data.get('title', '')
    query_selector = data.get('query_selector', '.content')
    target_collection = data.get('collection', collection_name)
    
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
def crawl_sitemap():
    """Crawl and insert data from sitemap"""
    data = request.get_json()
    sitemap_url = data.get('sitemap_url')
    target_collection = data.get('collection', collection_name)
    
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
def crawl_product():
    """Crawl and insert data from a product URL"""
    data = request.get_json()
    product_url = data.get('product_url')
    target_collection = data.get('collection', collection_name)
    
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
def search_data():
    """Search data in Qdrant collection"""
    data = request.get_json()
    query = data.get('query')
    limit = data.get('limit', 10)
    target_collection = data.get('collection', collection_name)
    
    if not query:
        return jsonify({"error": "Query is required"}), 400
    
    try:
        from services.vector_service import convert_to_vector
        query_vector = convert_to_vector(query)
        
        results = qdrant_client.search(
            collection_name=target_collection,
            query_vector=query_vector,
            limit=limit
        )
        
        formatted_results = [
            {
                "id": str(r.id),
                "score": r.score,
                "payload": r.payload
            }
            for r in results
        ]
        
        return jsonify({
            "results": formatted_results,
            "count": len(formatted_results)
        }), 200
    except Exception as e:
        logging.error(f"Error searching data: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/delete/<point_id>', methods=['DELETE'])
def delete_point(point_id):
    """Delete a specific point from collection"""
    target_collection = request.args.get('collection', collection_name)
    
    try:
        qdrant_client.delete(
            collection_name=target_collection,
            points_selector=[point_id]
        )
        return jsonify({
            "message": f"Point {point_id} deleted successfully",
            "collection": target_collection
        }), 200
    except Exception as e:
        logging.error(f"Error deleting point: {str(e)}")
        return jsonify({"error": str(e)}), 500

@admin_bp.route('/data/clear', methods=['DELETE'])
def clear_collection():
    """Clear all data from collection"""
    target_collection = request.args.get('collection', collection_name)
    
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
            "vectors_count": info.vectors_count,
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
def upload_file():
    """
    
    Request (multipart/form-data):
        - file: File object (REQUIRED)
        - title: Optional title (default: filename)
        - collection: Optional collection name (default: from config)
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
            return jsonify({
                "success": False,
                "error": "No file provided in request"
            }), 400
        
        file = request.files['file']
        
        if not file or file.filename == '':
            return jsonify({
                "success": False,
                "error": "No file selected"
            }), 400
        
        # Secure filename
        filename = secure_filename(file.filename)
        if not filename:
            return jsonify({
                "success": False,
                "error": "Invalid filename"
            }), 400
        
        # Validate file extension
        file_extension = os.path.splitext(filename)[1].lower()
        if not is_allowed_file(filename):
            return jsonify({
                "success": False,
                "error": f"File type '{file_extension}' not allowed. Supported: {', '.join(ALLOWED_EXTENSIONS)}"
            }), 400
        
        # Validate file size
        if not validate_file_size(file):
            return jsonify({
                "success": False,
                "error": "File too large. Maximum size: 10MB"
            }), 400
        
        # ===== 2. GET AND VALIDATE PARAMETERS =====
        title = request.form.get('title', '').strip()
        target_collection = request.form.get('collection', collection_name).strip()
        tags = request.form.get('tags', '').strip()
        parsing_mode = request.form.get('parsing_mode', 'chunk').strip()  # 'chunk', 'structured', or 'full'
        
        # Validate parsing_mode
        if parsing_mode not in ['chunk', 'structured', 'full']:
            return jsonify({
                "success": False,
                "error": "parsing_mode must be 'chunk', 'structured', or 'full'"
            }), 400
        
        # Validate and parse chunk_size (only used in chunk mode)
        try:
            chunk_size = int(request.form.get('chunk_size', DEFAULT_CHUNK_SIZE))
            if chunk_size < MIN_CHUNK_SIZE or chunk_size > MAX_CHUNK_SIZE:
                return jsonify({
                    "success": False,
                    "error": f"chunk_size must be between {MIN_CHUNK_SIZE} and {MAX_CHUNK_SIZE}"
                }), 400
        except ValueError:
            return jsonify({
                "success": False,
                "error": "chunk_size must be a valid integer"
            }), 400
        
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
            return jsonify({
                "success": False,
                "error": "No data extracted from file"
            }), 400
        
        logging.info(f"✓ File processed: {len(points_data)} points ready")
        
        # ===== 6. ENSURE COLLECTION EXISTS =====
        try:
            # Check if collection exists
            collections = qdrant_client.get_collections()
            collection_exists = any(c.name == target_collection for c in collections.collections)
            
            if not collection_exists:
                logging.info(f"📦 Collection '{target_collection}' not found, creating...")
                
                # Get vector size from first point
                vector_size = len(points_data[0]['vector'])
                
                qdrant_client.create_collection(
                    collection_name=target_collection,
                    vectors_config=VectorParams(
                        size=vector_size,
                        distance=Distance.COSINE
                    )
                )
                logging.info(f"✓ Created collection '{target_collection}' with vector_size={vector_size}")
                
                # ===== CREATE PAYLOAD INDEXES FOR OPTIMIZED QUERIES =====
                logging.info(f"🔍 Creating payload indexes for optimized filtering...")
                
                try:
                    # Index: file_id (KEYWORD - exact match for filtering by document)
                    qdrant_client.create_payload_index(
                        collection_name=target_collection,
                        field_name="file_id",
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    logging.info(f"  ✓ Created index: file_id (KEYWORD)")
                    
                    # Index: filename (KEYWORD - exact match for filtering by filename)
                    qdrant_client.create_payload_index(
                        collection_name=target_collection,
                        field_name="filename",
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    logging.info(f"  ✓ Created index: filename (KEYWORD)")
                    
                    # Index: created_at (DATETIME - for time-based filtering)
                    qdrant_client.create_payload_index(
                        collection_name=target_collection,
                        field_name="created_at",
                        field_schema=PayloadSchemaType.DATETIME
                    )
                    logging.info(f"  ✓ Created index: created_at (DATETIME)")
                    
                    # Index: embedding_model (KEYWORD - track which model was used)
                    qdrant_client.create_payload_index(
                        collection_name=target_collection,
                        field_name="embedding_model",
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    logging.info(f"  ✓ Created index: embedding_model (KEYWORD)")
                    
                    logging.info(f"✅ All payload indexes created successfully")
                    
                except Exception as idx_error:
                    # Non-fatal error - collection still works without indexes, just slower
                    logging.warning(f"⚠️ Failed to create some payload indexes: {str(idx_error)}")
                    logging.warning(f"⚠️ Collection will work but queries may be slower")
        
        except Exception as e:
            logging.error(f"Failed to create collection: {str(e)}")
            return jsonify({
                "success": False,
                "error": f"Failed to create collection '{target_collection}': {str(e)}"
            }), 500
        
        # ===== 7. BATCH UPSERT TO QDRANT =====
        total_points = len(points_data)
        
        # Calculate optimal batch size dynamically
        batch_size = get_optimal_batch_size(total_points)
        num_batches = (total_points + batch_size - 1) // batch_size  # Ceiling division
        
        logging.info(f"📤 Upserting {total_points} points in {num_batches} batch(es) (batch_size={batch_size})")
        
        try:
            for batch_idx in range(num_batches):
                start_idx = batch_idx * batch_size
                end_idx = min(start_idx + batch_size, total_points)
                
                batch_data = points_data[start_idx:end_idx]
                
                # Convert to PointStruct
                points = [
                    PointStruct(
                        id=point['id'],
                        vector=point['vector'],
                        payload=point['payload']
                    )
                    for point in batch_data
                ]
                
                # Upsert batch with retry logic
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        qdrant_client.upsert(
                            collection_name=target_collection,
                            points=points,
                            wait=True  # Wait for operation to complete
                        )
                        logging.info(f"  ✓ Batch {batch_idx + 1}/{num_batches}: uploaded {len(points)} points")
                        break  # Success, exit retry loop
                    except Exception as retry_error:
                        if attempt < max_retries - 1:
                            logging.warning(f"  ⚠️ Retry {attempt + 1}/{max_retries} for batch {batch_idx + 1}: {str(retry_error)}")
                            import time
                            time.sleep(2 ** attempt)  # Exponential backoff: 1s, 2s, 4s
                        else:
                            raise  # Final attempt failed, propagate error
        
        except Exception as e:
            logging.error(f"Failed to upsert to Qdrant: {str(e)}")
            return jsonify({
                "success": False,
                "error": f"Failed to insert data into Qdrant: {str(e)}"
            }), 500
        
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
                "batch_size": batch_size  # Use dynamic batch_size
            }
        }
        
        # Add tree structure if structured mode
        if parsing_mode == 'structured' and tree_structure:
            response_data["tree_structure"] = tree_structure
        
        return jsonify(response_data), 200
    
    
    except ValueError as ve:
        logging.error(f"❌ Validation error: {str(ve)}")
        return jsonify({
            "success": False,
            "error": str(ve)
        }), 400
    
    except Exception as e:
        logging.error(f"❌ Unexpected error: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Internal server error: {str(e)}"
        }), 500
    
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
            "collection": f"Optional collection name (default: {collection_name})",
            "tags": "Optional tags, comma-separated",
            "chunk_size": f"Optional chunk size: {MIN_CHUNK_SIZE}-{MAX_CHUNK_SIZE} chars (default: {DEFAULT_CHUNK_SIZE})"
        },
        "example_request": {
            "file": "document.pdf",
            "title": "My Document",
            "tags": "tag1, tag2",
            "chunk_size": 1000,
            "collection": "my_collection"
        },
        "example_response": {
            "success": True,
            "message": "File uploaded and processed successfully",
            "file_id": "550e8400-e29b-41d4-a716-446655440000",
            "filename": "document.pdf",
            "collection": "my_collection",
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
