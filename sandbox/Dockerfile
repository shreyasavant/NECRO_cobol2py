# Execution sandbox image: GnuCOBOL compiler + Python runtime. No application credentials inside.
FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends gnucobol3 python3 \
 && rm -rf /var/lib/apt/lists/*
RUN useradd -u 10001 -M -s /usr/sbin/nologin sandbox
USER 10001
WORKDIR /tmp
