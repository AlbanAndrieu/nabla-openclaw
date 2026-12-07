# syntax=docker/dockerfile:1
# Offline network-diagnosis devbox of the workstation (netdiag.py + read-only probe tools).
# Built while the network works, then run from the local image: no pull, no package, no DNS.
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
LABEL name="nabla-netdiag" version="0.1.0"

# Version follows the digest-pinned base.
# hadolint ignore=DL3008
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      iproute2 iputils-ping iputils-tracepath bind9-dnsutils python3 \
 && rm -rf /var/lib/apt/lists/*

COPY --chmod=0444 netdiag.py /usr/local/lib/netdiag.py

# Unprivileged: ICMP echo uses ping sockets (host net.ipv4.ping_group_range), tracepath uses UDP.
USER 65534:65534
ENTRYPOINT ["python3", "/usr/local/lib/netdiag.py"]
