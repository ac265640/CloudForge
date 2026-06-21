# Terraform worker — ephemeral container that runs one Terraform job then exits.
# Built on a slim image with Terraform + Azure CLI pre-installed.
# Designed to be spun up per job — never reused between deployments.

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV TERRAFORM_VERSION=1.8.4

# ── System dependencies ────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    unzip \
    git \
    ca-certificates \
    lsb-release \
    gnupg \
    python3 \
    python3-pip \
    && rm -rf /var/lib/apt/lists/*

# ── Terraform ─────────────────────────────────────────────────────────────
RUN curl -fsSL "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_amd64.zip" \
    -o /tmp/terraform.zip \
    && unzip /tmp/terraform.zip -d /usr/local/bin \
    && rm /tmp/terraform.zip \
    && terraform version

# ── Azure CLI ─────────────────────────────────────────────────────────────
RUN curl -sL https://aka.ms/InstallAzureCLIDeb | bash

WORKDIR /workspace

# The worker script is injected at runtime via environment variables / volume mount.
# Default CMD — override at runtime with the actual terraform commands.
CMD ["terraform", "version"]
