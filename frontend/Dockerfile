FROM node:24-alpine

WORKDIR /app

# Install dependencies with legacy peer deps for Expo / React 19 compatibility
COPY package.json package-lock.json ./
COPY scripts ./scripts
RUN npm ci --legacy-peer-deps

COPY . .

ENV NODE_ENV=production
ENV EXPO_PUBLIC_API_URL=http://localhost:8001

EXPOSE 8081

CMD ["npx", "expo", "start", "--web", "--port", "8081"]
