# Prerequisites

1. The databases are running (`04_N8N/databases`), and the `S3 account`
   credential exists. See [`../README.md`](../README.md).

   SeaweedFS speaks the S3 API, so n8n uses its normal **S3** node and
   credential.

2. The bucket `n8n-images` exists. The `04_N8N/databases` stack creates it on
   start. With the full e-commerce stack, create it once:

   ```bash
   docker exec ecommerce-seaweedfs sh -c 'echo "s3.bucket.create -name n8n-images" | weed shell'
   ```

# Steps

1. Run the workflow `3_5_1_SeaweedFS_Insert`

   Downloads an image from the internet and uploads it to the bucket `n8n-images`.

2. Run the workflow `3_5_2_SeaweedFS_GetFiles`

   Lists the images of product 1 in the shop's bucket `product-images`.

   S3 has no real folders. A "folder" is only a key prefix, and the S3 node lists
   one prefix level at a time. The shop keeps its images under
   `images/products/<id>/`, so the node sets **Folder Key** to
   `images/products/1/`. Without it, the node lists the bucket root, which has
   no files.
