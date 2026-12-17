FROM node:20-alpine

WORKDIR /app

ENV VITE_API_BASE=http://web:8000

COPY package*.json ./
RUN npm install

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]
