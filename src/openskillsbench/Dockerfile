FROM node:24
ARG CLAUDE_CODE_VERSION
RUN npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && install -d -o node -g node /work
USER node
WORKDIR /work
