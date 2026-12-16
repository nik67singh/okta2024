FROM mcr.microsoft.com/playwright:v1.64.1-noble

WORKDIR /app/studio-playwright

COPY studio-playwright/package.json studio-playwright/package-lock.json ./
RUN npm ci

COPY studio-playwright/ ./

ENV TEST_ENV=dev
ENV STUDIO_BASE_URL=https://studio.one.dev.atko.ai
ENV SECRET_NAME_LOCATOR=Okta_One_Studio_DEV_Credentials
ENV AWS_REGION=us-west-2

VOLUME ["/app/reports"]

# Playwright exits nonzero on failure, so this is the post-deploy gate.
CMD ["npm", "run", "test:canary"]
