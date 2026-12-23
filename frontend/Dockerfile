# The web app image: Next.js's standalone server, no dev dependencies, run as a normal user.
#   docker run -p 3000:3000 -e API_URL=http://api:8000 -e SITE_URL=https://usta.kg IMAGE
# Every setting is read at start-up (.env.example), so the same image serves staging and
# production.
FROM node:22-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-slim
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
