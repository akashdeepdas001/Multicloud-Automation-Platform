"""Cloud catalog and guardrail policies."""

# Abstract sizes mapped to each provider's instance type / flavor.
SIZES = {
    "small": {"aws": "t3.small", "azure": "Standard_B1ms", "openstack": "m1.small"},
    "medium": {"aws": "t3.medium", "azure": "Standard_B2s", "openstack": "m1.medium"},
    "large": {"aws": "m5.large", "azure": "Standard_D2s_v5", "openstack": "m1.large"},
}

# Illustrative USD per VM per month, NOT live pricing. OpenStack = internal chargeback.
MONTHLY_COST = {
    "aws": {"small": 17, "medium": 34, "large": 78},
    "azure": {"small": 17, "medium": 34, "large": 78},
    "openstack": {"small": 8, "medium": 16, "large": 32},
}

REGIONS = {
    "aws": ["ap-south-1", "ap-southeast-1", "us-east-1"],
    "azure": ["centralindia", "southindia", "eastus"],
    "openstack": ["RegionOne"],
}

POLICY = {
    "max_vms_per_request": 10,
    "environments": {
        # monthly budget per request; approval needed before apply
        "dev": {"budget": 200, "approval": False},
        "staging": {"budget": 500, "approval": False},
        "prod": {"budget": 2000, "approval": True},
    },
}
