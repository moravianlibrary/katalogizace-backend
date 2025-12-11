FROM katalogizace-base as BASE

COPY app /src/app/

# Create a non-root user
RUN useradd -m -u 1000 appuser
USER appuser