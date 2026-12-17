# 1. aşama: derleme
FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_TILE_URL
ARG VITE_TILE_ATTRIBUTION
RUN npm run build

# 2. aşama: statik dosyaları nginx ile sun
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
