# Cibles locales alignées sur la CI. Rien n'est déployé.
.PHONY: check secrets policy tests shell ansible status-page terraform

check: secrets policy tests

secrets:
	python3 scripts/scan_secrets.py .

policy:
	python3 scripts/validate_policy.py policy/tailscale/policy.hujson
	python3 tests/test_policy.py

tests: policy
	@if [ -f status-page/requirements-dev.txt ]; then \
		echo "page de statut : lancer (cd status-page && pytest -q) dans son venv" ; \
	fi

shell:
	shellcheck scripts/*.sh

ansible:
	cd ansible && ansible-lint playbooks roles
	cd ansible && ansible-playbook --syntax-check playbooks/harden.yml
	cd ansible && ansible-playbook --syntax-check playbooks/rollback.yml

status-page:
	cd status-page && pytest -q

terraform:
	terraform -chdir=datadog/terraform fmt -check
	terraform -chdir=datadog/terraform init -backend=false
	terraform -chdir=datadog/terraform validate
