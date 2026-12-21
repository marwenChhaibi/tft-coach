# Build: docker build -t tft-coach-frontend frontend
# Run:   docker run --rm -d --name tft-frontend -p 127.0.0.1:8780:80 --add-host=host.docker.internal:host-gateway tft-coach-frontend
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm test && npm run build

FROM nginx:alpine
# /api goes to the backend; override with -e BACKEND_URL=http://... at run time.
ENV BACKEND_URL=http://host.docker.internal:8765
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
