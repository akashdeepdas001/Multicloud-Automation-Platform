"""Turns a request into a Terraform workspace and runs it."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .catalog import MONTHLY_COST, POLICY, REGIONS, SIZES

MODULES = Path(__file__).resolve().parent.parent / "terraform"


def mode() -> str:
    """'simulate' (default, touches nothing) or 'terraform' (real resources)."""
    return os.getenv("EXECUTION_MODE", "simulate")


def estimate(spec: dict) -> int:
    return MONTHLY_COST[spec["cloud"]][spec["size"]] * spec["vm_count"]


def check_policy(spec: dict) -> list[str]:
    errors = []
    env = POLICY["environments"][spec["environment"]]
    if spec["region"] not in REGIONS[spec["cloud"]]:
        errors.append(f"region '{spec['region']}' is not allowed for {spec['cloud']}")
    if spec["vm_count"] > POLICY["max_vms_per_request"]:
        errors.append(f"vm_count exceeds limit of {POLICY['max_vms_per_request']}")
    cost = estimate(spec)
    if cost > env["budget"]:
        errors.append(f"estimated ${cost}/month exceeds {spec['environment']} budget ${env['budget']}")
    return errors


def tfvars(spec: dict) -> dict:
    return {
        "name": spec["name"],
        "region": spec["region"],
        "environment": spec["environment"],
        "owner": spec["owner"],
        "vm_count": spec["vm_count"],
        "instance_type": SIZES[spec["size"]][spec["cloud"]],
        "network_cidr": spec["network_cidr"],
        "ssh_public_key": spec["ssh_public_key"],
    }


def prepare(dep_id: str, spec: dict, data_dir: Path) -> Path:
    """One isolated directory (and state file) per deployment."""
    work = data_dir / "workspaces" / dep_id
    work.mkdir(parents=True, exist_ok=True)
    for f in (MODULES / spec["cloud"]).glob("*.tf"):
        shutil.copy(f, work / f.name)
    (work / "terraform.tfvars.json").write_text(json.dumps(tfvars(spec), indent=2))
    return work


def _tf(work: Path, *args: str) -> str:
    binary = os.getenv("TF_BIN", "terraform")
    try:
        p = subprocess.run([binary, *args], cwd=work, capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"could not run {binary}: {e}") from e
    out = p.stdout + p.stderr
    if p.returncode:
        raise RuntimeError(out[-4000:])
    return out


def plan(work: Path, spec: dict) -> str:
    if mode() == "simulate":
        t = SIZES[spec["size"]][spec["cloud"]]
        return (f"[SIMULATED] {spec['cloud']} {spec['region']}: 1 network, 1 subnet, "
                f"1 firewall rule set, {spec['vm_count']} x {t}")
    _tf(work, "init", "-input=false", "-no-color")
    return _tf(work, "plan", "-input=false", "-no-color", "-out=tfplan")


def apply(work: Path) -> str:
    if mode() == "simulate":
        return "[SIMULATED] apply complete"
    return _tf(work, "apply", "-input=false", "-no-color", "tfplan")


def destroy(work: Path) -> str:
    if mode() == "simulate":
        return "[SIMULATED] destroy complete"
    _tf(work, "init", "-input=false", "-no-color")
    return _tf(work, "destroy", "-input=false", "-no-color", "-auto-approve")
