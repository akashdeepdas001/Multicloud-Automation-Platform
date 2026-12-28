terraform {
  required_providers {
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = "~> 3.0"
    }
  }
}

# Credentials come from OS_* variables or clouds.yaml (OS_CLOUD).
provider "openstack" {
  region = var.region
}

data "openstack_networking_network_v2" "external" {
  name = var.external_network
}

resource "openstack_networking_network_v2" "this" {
  name = "${var.name}-net"
}

resource "openstack_networking_subnet_v2" "this" {
  name       = "${var.name}-subnet"
  network_id = openstack_networking_network_v2.this.id
  cidr       = cidrsubnet(var.network_cidr, 8, 1)
  ip_version = 4
}

resource "openstack_networking_router_v2" "this" {
  name                = "${var.name}-router"
  external_network_id = data.openstack_networking_network_v2.external.id
}

resource "openstack_networking_router_interface_v2" "this" {
  router_id = openstack_networking_router_v2.this.id
  subnet_id = openstack_networking_subnet_v2.this.id
}

resource "openstack_networking_secgroup_v2" "this" {
  name = "${var.name}-sg"
}

resource "openstack_networking_secgroup_rule_v2" "ssh" {
  count             = var.admin_cidr == null ? 0 : 1
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_ip_prefix  = var.admin_cidr
  security_group_id = openstack_networking_secgroup_v2.this.id
}

resource "openstack_compute_keypair_v2" "this" {
  name       = "${var.name}-key"
  public_key = var.ssh_public_key
}

resource "openstack_compute_instance_v2" "vm" {
  count           = var.vm_count
  name            = "${var.name}-${count.index}"
  image_name      = var.image_name
  flavor_name     = var.instance_type
  key_pair        = openstack_compute_keypair_v2.this.name
  security_groups = [openstack_networking_secgroup_v2.this.name]
  metadata        = { environment = var.environment, owner = var.owner, managed_by = "mcap" }

  network {
    uuid = openstack_networking_network_v2.this.id
  }
  depends_on = [openstack_networking_router_interface_v2.this]
}

output "private_ips" {
  value = openstack_compute_instance_v2.vm[*].access_ip_v4
}
