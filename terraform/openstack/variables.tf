variable "name" { type = string }
variable "region" { type = string }
variable "environment" { type = string }
variable "owner" { type = string }
variable "vm_count" { type = number }
variable "instance_type" { type = string }
variable "network_cidr" { type = string }
variable "ssh_public_key" { type = string }

variable "admin_cidr" {
  type        = string
  default     = null
  description = "CIDR allowed to SSH in. No inbound SSH when unset."
}

variable "image_name" {
  type    = string
  default = "ubuntu-22.04"
}

variable "external_network" {
  type    = string
  default = "public"
}
