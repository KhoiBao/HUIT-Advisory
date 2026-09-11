"""Build schema-v2 data from originals into a NEW collection, never clear active data."""
import argparse
import json
from pathlib import Path
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, PayloadSchemaType
from services.config_service import config
from services.file_service import process_file_for_qdrant


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, help='JSON list of {path, metadata, parsing_mode}')
    parser.add_argument('--collection', required=True, help='New candidate collection name')
    parser.add_argument('--write', action='store_true', help='Create candidate collection and upload prepared points')
    args = parser.parse_args()
    if args.collection == config['collection_name']:
        parser.error('Use a new collection; the configured chat collection is protected.')
    manifest_path = Path(args.manifest).resolve()
    entries = json.loads(manifest_path.read_text())
    all_points = []
    for entry in entries:
        path = (manifest_path.parent / entry['path']).resolve()
        points, _, stats, _ = process_file_for_qdrant(
            str(path), path.name, metadata=entry.get('metadata', {}),
            parsing_mode=entry.get('parsing_mode', 'structured'))
        all_points.extend(points)
        print(json.dumps({'file': path.name, 'stats': stats}, ensure_ascii=False))
    if not all_points:
        parser.error('Manifest produced no points')
    print(f'Prepared {len(all_points)} points for {args.collection}')
    if not args.write:
        print('Dry run complete. No Qdrant data was written.')
        return
    client = QdrantClient(url=config['url'], api_key=config['api_key'])
    if client.collection_exists(args.collection):
        parser.error('Candidate collection already exists; choose a new name.')
    client.create_collection(args.collection, vectors_config=VectorParams(
        size=len(all_points[0]['vector']), distance=Distance.COSINE))
    for field in ['file_id', 'section_id', 'section', 'parent_section_id', 'program', 'cohort']:
        client.create_payload_index(args.collection, field, PayloadSchemaType.KEYWORD, wait=True)
    for field in ['curriculum_year', 'issued_year', 'chunk_index']:
        client.create_payload_index(args.collection, field, PayloadSchemaType.INTEGER, wait=True)
    for start in range(0, len(all_points), 64):
        client.upsert(args.collection, [PointStruct(**p) for p in all_points[start:start+64]], wait=True)
    print('Candidate created. Evaluate it before changing the chat collection config.')


if __name__ == '__main__':
    main()
