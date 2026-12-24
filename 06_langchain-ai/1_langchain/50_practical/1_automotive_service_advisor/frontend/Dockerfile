# The service desk UI as a container image: build the React app, then serve the files with nginx.
#   docker build -t localhost/service-desk-frontend:1.0 frontend

# 1. build - Node.js is needed only here
FROM docker.io/library/node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# 2. serve - the final image is nginx + static files, no Node.js
FROM docker.io/nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
ENV BACKEND_URL=http://backend:8000
EXPOSE 8080
