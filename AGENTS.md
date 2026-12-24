# Agent instructions

## Dependencies and image scanning

- Never use `aquasecurity/trivy-action` or `setup-trivy`: their tags were hijacked
  in March 2026 (GHSA-69fq-xp46-6x23). Run Trivy through `scripts/scan-image.sh`.
- Set the Trivy version only in the `FROM` line of `.github/trivy/Dockerfile`.
- Ask before adding Trivy ignore entries or loosening the scan.
- Pin container images as `tag@sha256:digest`, and GitHub Actions to full commit
  hashes with a version comment.
- Use Dependabot, not Renovate, and do not enable auto-merge.

## Releases

- Pushing a `v*.*.*` tag publishes the image. Ask before creating or pushing one.
- Never reuse or move a published version tag.
