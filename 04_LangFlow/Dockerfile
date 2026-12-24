# LangFlow + the component bundles this course uses
#
# Since 1.13 the stock image ships only the core components. Qdrant,
# Wikipedia, PGVector, MongoDB, Elasticsearch and ~60 other integrations
# moved to the separate `lfx-bundles` package. A flow that uses one of them
# fails with "The 'qdrant' components moved to the 'lfx-bundles'
# distribution" until the bundle is installed.
#
# lfx-bundles is versioned on its own: 1.2.x pairs with lfx/langflow 1.13.x,
# 1.3.x already needs lfx 1.14 (dev). Bump both pins together.
#
# The image is RHEL 10 (UBI) with Python 3.14 since 1.13 - no apt-get.
FROM langflowai/langflow:1.13.0

RUN /app/.venv/bin/pip install --no-cache-dir \
      "lfx==1.13.0" \
      "lfx-bundles[qdrant,wikipedia,pgvector,mongodb,elastic]==1.2.4"
