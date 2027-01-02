# The web app. Build from the repository root, because the design tokens live in ../design-system:
#   docker build -f frontend/Dockerfile -t truestead-web .
FROM node:26-slim AS build
# Node 25 and later ship without corepack. Keep in step with packageManager in package.json.
RUN npm install --global pnpm@10.12.1
WORKDIR /repo/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY design-system ../design-system
COPY frontend ./
# Next.js writes the /api rewrites into the build, so the API's address is fixed here.
ARG API_BASE_URL=http://api:8000
ENV API_BASE_URL=$API_BASE_URL NEXT_TELEMETRY_DISABLED=1
RUN pnpm build && pnpm prune --prod

FROM node:26-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 API_BASE_URL=http://api:8000
WORKDIR /repo/frontend
COPY --from=build --chown=node:node /repo /repo
USER node
EXPOSE 3000
CMD ["node_modules/.bin/next", "start"]
