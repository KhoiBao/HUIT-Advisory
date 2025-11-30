from flask import Blueprint, request, jsonify
from services.config_service import config
from services.knowledge_service import insert_from_url
from services.crawl_service import crawl_sitemap_and_insert, crawl_product_insert
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
import logging

logging.basicConfig(level=logging.INFO)

admin_bp = Blueprint('admin', __name__)

# Initialize Qdrant client
qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'])
collection_name = config['collection_name']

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
