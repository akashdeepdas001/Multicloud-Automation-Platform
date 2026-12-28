# Enterprise Multi-Cloud Infrastructure Automation Platform

Self-service portal and REST API that provisions a network, firewall rules and Linux VMs
on **AWS, Azure or OpenStack** through Terraform, with guardrails in front.

## Architecture

    Browser / CI --> FastAPI (API key, roles) --> Policy engine (region, VM limit, budget)
                          |                              |
                     SQLite (state, audit)     Approval gate (prod)
                                                         |
                                        Terraform workspace per deployment
                                              AWS | Azure | OpenStack

## Run

    pip install -r requirements.txt
    export API_KEYS='change-me-dev:asha:developer,change-me-approver:ravi:approver'
    uvicorn app.main:create_app --factory

Open http://127.0.0.1:8000 (API docs at /docs). Or: `cp .env.example .env && docker compose up --build`.
Tests: `pip install -r requirements-dev.txt && python -m pytest -q`

## API

| Method | Path | Purpose |
|---|---|---|
| POST | /api/deployments | Request (policy checked) |
| POST | /api/deployments/{id}/approve | Approve prod (approver, not the requester) |
| POST | /api/deployments/{id}/apply | Provision |
| POST | /api/deployments/{id}/destroy | Tear down |
| GET | /api/deployments, /api/audit, /api/catalog | Read |

## Real provisioning

The default `EXECUTION_MODE=simulate` creates nothing. `EXECUTION_MODE=terraform` creates
billable resources, so test with one small dev VM and destroy it after.

- AWS: standard `AWS_*` credentials
- Azure: `az login` or `ARM_*` variables, plus `ARM_SUBSCRIPTION_ID`; use an ssh-rsa key
- OpenStack: `OS_*` or `OS_CLOUD`; override `TF_VAR_image_name`, `TF_VAR_external_network`
- SSH is closed unless you set `TF_VAR_admin_cidr` (VMs get private IPs only)
- With Docker, add these variables under `environment:` in docker-compose.yml

## Limits (before production use)

- API keys stand in for SSO (use OIDC/Keycloak)
- Terraform state is local per workspace (move to a remote backend with locking)
- Jobs run in-process; a restart mid-apply leaves status `applying` (use a job queue)
- Budgets are per request, not per team; costs are made-up estimates, not live pricing
- Duplicate deployment names in one account can collide
- The `apply` step plans and applies together, with no human review of the plan

## Roadmap

Kubernetes clusters (EKS, AKS, Magnum), bare metal via Ironic, drift detection,
plan review before apply, and Crossplane/Karmada as an alternative control plane.
