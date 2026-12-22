# The web app is plain files (Next.js static export), served by nginx.
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The browser calls the API directly, so its public URL is built into the app.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG RENDER_GIT_COMMIT
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL RENDER_GIT_COMMIT=$RENDER_GIT_COMMIT NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM nginx:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/out /usr/share/nginx/html
EXPOSE 3000
