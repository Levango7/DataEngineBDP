package model

import (
	"testing"

	"github.com/stretchr/testify/assert"
)

func TestBareMetalCluster_TableName(t *testing.T) {
	assert.Equal(t, "baremetal_clusters", BareMetalCluster{}.TableName())
}

func TestBareMetalNode_TableName(t *testing.T) {
	assert.Equal(t, "baremetal_nodes", BareMetalNode{}.TableName())
}

func TestBareMetalNode_ToSpec(t *testing.T) {
	n := &BareMetalNode{
		Hostname:          "node-1",
		Role:              NodeRoleControlPlane,
		ManagementIP:      "192.168.10.20",
		ManagementCIDR:    "192.168.10.0/24",
		ManagementGateway: "192.168.10.1",
		Nameserver:        "10.0.0.1",
		OSImage:           "ubuntu-24.04.iso",
		BMCHost:           "bmc-1",
		BMCUsername:       "admin",
		BMCPassword:       "secret",
		BMCVendor:         "dell",
	}
	spec := n.ToSpec()
	assert.Equal(t, "node-1", spec.Hostname)
	assert.Equal(t, NodeRoleControlPlane, spec.Role)
	assert.Equal(t, "192.168.10.20", spec.ManagementIP)
	assert.Equal(t, "192.168.10.0/24", spec.ManagementCIDR)
	assert.Equal(t, "192.168.10.1", spec.ManagementGateway)
	assert.Equal(t, "10.0.0.1", spec.Nameserver)
	assert.Equal(t, "ubuntu-24.04.iso", spec.OSImage)
	assert.Equal(t, "bmc-1", spec.BMC.Host)
	assert.Equal(t, "admin", spec.BMC.Username)
	assert.Equal(t, "secret", spec.BMC.Password)
	assert.Equal(t, "dell", spec.BMC.Vendor)
}

func TestNetworkProfile_JSONFields(t *testing.T) {
	p := NetworkProfile{Cni: "calico", PodCIDR: "10.244.0.0/16", MTU: 1500}
	assert.Equal(t, "calico", p.Cni)
	assert.Equal(t, 1500, p.MTU)
}
