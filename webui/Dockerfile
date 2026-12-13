# syntax=docker/dockerfile:1

FROM node:26-slim AS build

WORKDIR /app

# Pinned rather than left to corepack's default, so the image resolves the
# lockfile the same way the host does.
RUN npm install -g pnpm@11.9.0

COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,target=/pnpm-store \
    pnpm config set store-dir /pnpm-store && pnpm install --frozen-lockfile

COPY . .
RUN pnpm build

FROM nginx:1.31-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
