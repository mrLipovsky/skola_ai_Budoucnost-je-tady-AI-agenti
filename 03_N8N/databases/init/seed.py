"""Load the data/ folder into Elasticsearch, Qdrant and SeaweedFS.

Postgres and MongoDB load their data themselves (init/postgres.sql, init/mongo.js)
on the first start of an empty volume. These three databases have no such init
folder, so this script runs once after them as the `seed` service in
docker-compose.yml.

Python standard library only - nothing to install. A store that already has
its data is skipped, so restarting the stack never adds duplicates.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/dataset"))
ES_URL = os.environ.get("ES_URL", "http://elasticsearch:9200")
QDRANT_URL = os.environ.get("QDRANT_URL", "http://qdrant:6333")
FILER_URL = os.environ.get("FILER_URL", "http://seaweedfs:8888")


def request(method, url, body=None, content_type="application/json"):
    """Send one HTTP request; retry while the server is still starting up."""
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
    for attempt in range(30):
        req = urllib.request.Request(url, data=body, method=method)
        if body is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, ConnectionError):
            time.sleep(2)  # not listening yet
    sys.exit(f"Gave up waiting for {url}")


def read_json(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Elasticsearch - full-text search over products
# ---------------------------------------------------------------------------
def seed_elasticsearch():
    index = f"{ES_URL}/products"
    if request("HEAD", index)[0] == 200:
        print("elasticsearch: index 'products' exists, skipped")
        return

    mapping = {
        "mappings": {
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "description": {"type": "text"},
                "category": {"type": "keyword"},
                "brand": {"type": "keyword"},
                "price": {"type": "float"},
                "rating": {"type": "float"},
                "tags": {"type": "keyword"},
                "created_at": {"type": "date"},
            }
        }
    }
    status, body = request("PUT", index, mapping)
    if status != 200:
        sys.exit(f"elasticsearch: create index failed: {body.decode()}")

    # The _bulk API takes NDJSON: an action line, then the document, per product.
    lines = []
    for p in read_json("products.json"):
        doc = {
            "id": p["id"],
            "sku": p["sku"],
            "name": p["name"],
            "description": p["description"],
            "category": p["category"],
            "brand": p["brand"],
            "price": p["price"],
            "rating": p["rating"],
            "review_count": p["review_count"],
            "in_stock": p["in_stock"],
            "tags": p["tags"],
            "features": p["features"],
            "main_image_url": f"http://localhost:8333/product-images/{p['images']['main_image']}",
            "created_at": p["created_at"].replace(" ", "T"),
        }
        lines.append(json.dumps({"index": {"_id": p["id"]}}))
        lines.append(json.dumps(doc))
    status, body = request(
        "POST", f"{index}/_bulk?refresh=true", ("\n".join(lines) + "\n").encode(),
        content_type="application/x-ndjson",
    )
    result = json.loads(body)
    if status != 200 or result.get("errors"):
        sys.exit(f"elasticsearch: bulk load failed: {body.decode()[:500]}")
    print(f"elasticsearch: indexed {len(result['items'])} products into 'products'")


# ---------------------------------------------------------------------------
# Qdrant - vectors for semantic search over products
# ---------------------------------------------------------------------------
def seed_qdrant():
    collection = f"{QDRANT_URL}/collections/product_embeddings"
    status, body = request("GET", f"{collection}/exists")
    if status == 200 and json.loads(body)["result"]["exists"]:
        print("qdrant: collection 'product_embeddings' exists, skipped")
        return

    # The vectors are precomputed with all-MiniLM-L6-v2 (384 dimensions), so the
    # stack starts without a model. Search with the same model (Ollama
    # all-minilm:l6-v2 in n8n). The payload uses the {content, metadata} shape
    # that the n8n Qdrant node reads.
    points = read_json("product_embeddings.json")
    status, body = request(
        "PUT", collection,
        {"vectors": {"size": len(points[0]["vector"]), "distance": "Cosine"}},
    )
    if status != 200:
        sys.exit(f"qdrant: create collection failed: {body.decode()}")

    status, body = request("PUT", f"{collection}/points?wait=true", {"points": points})
    if status != 200:
        sys.exit(f"qdrant: upsert failed: {body.decode()[:500]}")
    print(f"qdrant: upserted {len(points)} points into 'product_embeddings'")


# ---------------------------------------------------------------------------
# SeaweedFS - product images (S3 bucket `product-images`)
# ---------------------------------------------------------------------------
def seed_seaweedfs():
    # A bucket in SeaweedFS is a folder under /buckets in its filer. Writing a
    # file through the filer's plain HTTP API creates the bucket on the way, and
    # needs no S3 request signing. Over S3, the same files are then served
    # from http://localhost:8333/product-images/<key>.
    bucket = f"{FILER_URL}/buckets/product-images"
    if request("GET", f"{bucket}/")[0] == 200:
        print("seaweedfs: bucket 'product-images' exists, skipped")
    else:
        images = sorted((DATA_DIR / "images").rglob("*.webp"))
        for path in images:
            key = path.relative_to(DATA_DIR).as_posix()  # images/products/1/X.webp
            status, body = request("PUT", f"{bucket}/{key}", path.read_bytes(), "image/webp")
            if status not in (200, 201):
                sys.exit(f"seaweedfs: upload of {key} failed: {body.decode()}")
        print(f"seaweedfs: uploaded {len(images)} images into 'product-images'")

    # Empty sandbox bucket for the n8n insert workflow (3_5_1_SeaweedFS_Insert).
    # POST to a path ending in "/" creates a folder; 409 = it already exists.
    status, _ = request("POST", f"{FILER_URL}/buckets/n8n-images/")
    if status not in (201, 409):
        sys.exit(f"seaweedfs: create bucket 'n8n-images' failed ({status})")
    print("seaweedfs: bucket 'n8n-images' ready")


if __name__ == "__main__":
    seed_elasticsearch()
    seed_qdrant()
    seed_seaweedfs()
    print("seed: done")
