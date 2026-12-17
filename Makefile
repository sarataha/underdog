# One entry point for local runs and CI. Scanners run as images pinned by
# digest, so local results match CI and no tools need installing.

TRIVY   := aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
SEMGREP := semgrep/semgrep:1.190.0@sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402
SYFT    := anchore/syft:v1.58.0@sha256:1be4f32a53fdf0e20751603b88a26853044648089a017cc5cad7f5778a9fda03
KYVERNO := ghcr.io/kyverno/kyverno-cli:v1.20.0@sha256:bd2b8b7c9d550ecf04e0bacaf351adce2f82ce67fd3f291075edcee7f8ab4ab4

RUN := docker run --rm -v "$(CURDIR)":/src -w /src
OUT := reports

.PHONY: help check lint test policies security trivy semgrep sbom clean

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

check: lint test policies security ## Everything CI runs

lint: ## Ruff lint and format check
	uv run ruff check
	uv run ruff format --check

test: ## Unit tests
	uv run pytest

policies: ## Kyverno policy tests
	$(RUN) -w /src/tests/policies $(KYVERNO) test . --require-tests

security: trivy semgrep sbom ## All security scans

$(OUT):
	mkdir -p $(OUT)

trivy: $(OUT) ## Vulnerabilities, secrets and misconfigurations; fails on HIGH/CRITICAL
	$(RUN) $(TRIVY) fs --quiet --scanners vuln,secret,misconfig \
		--ignorefile .trivyignore.yaml \
		--skip-dirs .venv --skip-dirs clusters/underdog/flux-system \
		--skip-dirs tests/policies \
		--format sarif --output $(OUT)/trivy.sarif .
	$(RUN) $(TRIVY) fs --quiet --scanners vuln,secret,misconfig \
		--ignorefile .trivyignore.yaml \
		--skip-dirs .venv --skip-dirs clusters/underdog/flux-system \
		--skip-dirs tests/policies \
		--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 .

semgrep: $(OUT) ## Python static analysis; fails on findings
	$(RUN) $(SEMGREP) semgrep scan --config p/python --metrics=off --error \
		--sarif-output=$(OUT)/semgrep.sarif underdog gpu

sbom: $(OUT) ## SPDX software bill of materials for the repository
	$(RUN) $(SYFT) scan dir:. --exclude ./.venv --source-name underdog -o spdx-json=$(OUT)/sbom.spdx.json

clean: ## Remove reports
	rm -rf $(OUT)
