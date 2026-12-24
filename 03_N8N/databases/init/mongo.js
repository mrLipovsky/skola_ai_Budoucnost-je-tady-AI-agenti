// Runs once, on the first start of an empty MongoDB volume
// (mongosh runs every *.js file in /docker-entrypoint-initdb.d).
//
// A document database stores the review as it comes: nested objects
// (helpfulness, metadata) and arrays (pros, cons) stay nested.

const fs = require("fs");

const products = JSON.parse(fs.readFileSync("/dataset/products.json", "utf8"));
const reviews = JSON.parse(fs.readFileSync("/dataset/reviews.json", "utf8"));

const categoryOf = Object.fromEntries(products.map((p) => [p.id, p.category]));

db = db.getSiblingDB("ecommerce");

db.product_reviews.insertMany(
  reviews.map(({ id, ...review }) => ({
    _id: id,
    ...review,
    product_category: categoryOf[review.product_id],
  }))
);

db.product_reviews.createIndex({ product_id: 1 });
db.product_reviews.createIndex({ rating: 1 });

print(`product_reviews: ${db.product_reviews.countDocuments()} documents`);
