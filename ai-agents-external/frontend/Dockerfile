FROM public.ecr.aws/docker/library/node:22-alpine AS build
WORKDIR /app

COPY package*.json ./


RUN npm i

COPY vite.config.js ./
COPY tsconfig.json ./
COPY src ./src
RUN npm run build


FROM public.ecr.aws/docker/library/nginx:1.27-alpine AS runtime
ARG backendEndpoint
ARG useSSE


COPY local/nginx.conf /etc/nginx/conf.d/default.conf
COPY local/Client.html /usr/share/nginx/html/Client.html

RUN echo "export const chatWidgetEnv = { backendEndpoint: \"${backendEndpoint}\", useSSE: ${useSSE} };" > /usr/share/nginx/html/env-config.js

COPY --from=build /app/dist /usr/share/nginx/html/dist

EXPOSE 8000
