package handler

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/Levango7/DataEngineBDP/query-api/internal/k3sclient"
)

// ---- PrometheusQueryClient ----

func newPromServer(t *testing.T, handler func(q string) (int, string)) *PrometheusQueryClient {
	t.Helper()
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query().Get("query")
		code, body := handler(q)
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(code)
		_, _ = w.Write([]byte(body))
	}))
	t.Cleanup(srv.Close)
	return NewPrometheusQueryClient(srv.URL, 5*time.Second)
}

func TestPromQueryScalar_success(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[1234,"42"]}]}}`
	})
	v, err := c.QueryScalar(context.Background(), "up")
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if v != 42 {
		t.Fatalf("want 42, got %v", v)
	}
}

func TestPromQueryScalar_emptyResult(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 200, `{"status":"success","data":{"resultType":"vector","result":[]}}`
	})
	v, err := c.QueryScalar(context.Background(), "up")
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if v != 0 {
		t.Fatalf("want 0, got %v", v)
	}
}

func TestPromQueryScalar_errorStatus(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 200, `{"status":"error","error":"bad query"}`
	})
	if _, err := c.QueryScalar(context.Background(), "up"); err == nil {
		t.Fatal("want error for status=error")
	}
}

func TestPromQueryScalar_non200(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 503, `upstream unavailable`
	})
	if _, err := c.QueryScalar(context.Background(), "up"); err == nil {
		t.Fatal("want error for non-200")
	}
}

func TestPromQueryScalar_badValueType(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[1234,{"a":1}]}]}}`
	})
	if _, err := c.QueryScalar(context.Background(), "up"); err == nil {
		t.Fatal("want error for non-string value")
	}
}

func TestPromQueryScalar_unparseableValue(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[1234,"notanumber"]}]}}`
	})
	if _, err := c.QueryScalar(context.Background(), "up"); err == nil {
		t.Fatal("want error for unparseable value")
	}
}

func TestPromQueryOverview(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		switch {
		case strings.Contains(q, "count(count(up"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"3"]}]}}`
		case strings.Contains(q, "count(kube_node_info)"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"12"]}]}}`
		case strings.Contains(q, "kube_node_status_condition"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"11"]}]}}`
		default:
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"0.25"]}]}}`
		}
	})
	clusters, total, ready, latency, err := c.QueryOverview(context.Background())
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if clusters != 3 || total != 12 || ready != 11 {
		t.Fatalf("want 3/12/11, got %d/%d/%d", clusters, total, ready)
	}
	if latency != 0.25 {
		t.Fatalf("want latency 0.25, got %v", latency)
	}
}

func TestPromQueryOverview_latencyFailureNonFatal(t *testing.T) {
	c := newPromServer(t, func(q string) (int, string) {
		switch {
		case strings.Contains(q, "count(count(up"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"1"]}]}}`
		case strings.Contains(q, "count(kube_node_info)"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"2"]}]}}`
		case strings.Contains(q, "kube_node_status_condition"):
			return 200, `{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[0,"2"]}]}}`
		default: // latency query fails
			return 200, `{"status":"error","error":"nope"}`
		}
	})
	_, _, _, latency, err := c.QueryOverview(context.Background())
	if err != nil {
		t.Fatalf("latency failure must be non-fatal, got err: %v", err)
	}
	if latency != 0 {
		t.Fatalf("want latency 0 on failure, got %v", latency)
	}
}

func TestPromBaseURL_trimsTrailingSlash(t *testing.T) {
	c := NewPrometheusQueryClient("http://prom:9090/", 5*time.Second)
	if c.BaseURL() != "http://prom:9090" {
		t.Fatalf("want trimmed base URL, got %q", c.BaseURL())
	}
}

// ---- AlertmanagerClient ----

func newAlertServer(t *testing.T, handler func(method, path string) (int, string)) *AlertmanagerClient {
	t.Helper()
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		code, body := handler(r.Method, r.URL.Path)
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(code)
		_, _ = w.Write([]byte(body))
	}))
	t.Cleanup(srv.Close)
	return NewAlertmanagerClient(srv.URL, 5*time.Second)
}

func TestAlertListAlerts(t *testing.T) {
	c := newAlertServer(t, func(m, p string) (int, string) {
		return 200, `[{"fingerprint":"f1","labels":{"alertname":"HighCPU"},"status":"firing"}]`
	})
	alerts, err := c.ListAlerts(context.Background())
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if len(alerts) != 1 || alerts[0].Fingerprint != "f1" || alerts[0].Labels["alertname"] != "HighCPU" {
		t.Fatalf("unexpected alerts: %+v", alerts)
	}
}

func TestAlertListAlerts_empty(t *testing.T) {
	c := newAlertServer(t, func(m, p string) (int, string) {
		return 200, `[]`
	})
	alerts, err := c.ListAlerts(context.Background())
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if len(alerts) != 0 {
		t.Fatalf("want empty, got %d", len(alerts))
	}
}

func TestAlertListAlerts_non200(t *testing.T) {
	c := newAlertServer(t, func(m, p string) (int, string) {
		return 500, `boom`
	})
	if _, err := c.ListAlerts(context.Background()); err == nil {
		t.Fatal("want error for non-200")
	}
}

func TestAlertSilenceAlert(t *testing.T) {
	c := newAlertServer(t, func(m, p string) (int, string) {
		if m != http.MethodPost || p != "/api/v2/silences" {
			return 404, `{}`
		}
		return 200, `{"silenceId":"sid-123"}`
	})
	id, err := c.SilenceAlert(context.Background(), "HighCPU", "ops", "maintenance", time.Hour)
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if id != "sid-123" {
		t.Fatalf("want sid-123, got %q", id)
	}
}

func TestAlertSilenceAlert_non200(t *testing.T) {
	c := newAlertServer(t, func(m, p string) (int, string) {
		return 500, `boom`
	})
	if _, err := c.SilenceAlert(context.Background(), "HighCPU", "ops", "x", time.Hour); err == nil {
		t.Fatal("want error for non-200")
	}
}

func TestAlertBaseURL_trimsTrailingSlash(t *testing.T) {
	c := NewAlertmanagerClient("http://alert:9093/", 5*time.Second)
	if c.BaseURL() != "http://alert:9093" {
		t.Fatalf("want trimmed base URL, got %q", c.BaseURL())
	}
}

// ---- cluster helpers ----

func TestParseMemoryGi(t *testing.T) {
	cases := []struct {
		in   string
		want float64
	}{
		{"", 0},
		{"2Gi", 2},
		{"2GI", 2},
		{"2048Mi", 2},
		{"2097152Ki", 2},
		{"2147483648", 2}, // 裸字节
		{"2Ti", 2048},
		{"abc", 0},
	}
	for _, tc := range cases {
		if got := parseMemoryGi(tc.in); got != tc.want {
			t.Errorf("parseMemoryGi(%q)=%v want %v", tc.in, got, tc.want)
		}
	}
}

func nodeWithCondition(condType, status string) k3sclient.NodeItem {
	var n k3sclient.NodeItem
	n.Metadata.Name = "n1"
	n.Status.Conditions = append(n.Status.Conditions, struct {
		Type   string `json:"type"`
		Status string `json:"status"`
	}{Type: condType, Status: status})
	return n
}

func TestNodeStatus(t *testing.T) {
	if nodeStatus(nodeWithCondition("Ready", "True")) != "ready" {
		t.Fatal("want ready")
	}
	if nodeStatus(nodeWithCondition("Ready", "False")) != "notReady" {
		t.Fatal("want notReady")
	}
}

func TestNodeRoles(t *testing.T) {
	var n k3sclient.NodeItem
	n.Metadata.Labels = map[string]string{"node-role.kubernetes.io/master": "", "node-role.kubernetes.io/control-plane": ""}
	roles := nodeRoles(n)
	if len(roles) != 2 || roles[0] != "control-plane" || roles[1] != "master" {
		t.Fatalf("want sorted [control-plane master], got %v", roles)
	}
	var empty k3sclient.NodeItem
	if r := nodeRoles(empty); len(r) != 1 || r[0] != "worker" {
		t.Fatalf("want [worker], got %v", r)
	}
}

func TestCountPodsOnNode(t *testing.T) {
	var pods k3sclient.PodList
	for _, name := range []string{"a", "b"} {
		var p k3sclient.PodItem
		p.Metadata.Name = name
		p.Spec.NodeName = "n1"
		pods.Items = append(pods.Items, p)
	}
	var other k3sclient.PodItem
	other.Spec.NodeName = "n2"
	pods.Items = append(pods.Items, other)
	if got := countPodsOnNode(&pods, "n1"); got != 2 {
		t.Fatalf("want 2, got %d", got)
	}
}

func TestSumCPURequest(t *testing.T) {
	var p k3sclient.PodItem
	p.Spec.Containers = append(p.Spec.Containers,
		struct {
			Resources struct {
				Requests struct {
					CPU    string `json:"cpu"`
					Memory string `json:"memory"`
				} `json:"requests"`
			} `json:"resources"`
		}{},
	)
	p.Spec.Containers[0].Resources.Requests.CPU = "500m"
	if got := sumCPURequest(p); got != 0.5 {
		t.Fatalf("want 0.5, got %v", got)
	}
}

func TestSumMemRequestMi(t *testing.T) {
	var p k3sclient.PodItem
	p.Spec.Containers = append(p.Spec.Containers,
		struct {
			Resources struct {
				Requests struct {
					CPU    string `json:"cpu"`
					Memory string `json:"memory"`
				} `json:"requests"`
			} `json:"resources"`
		}{},
	)
	p.Spec.Containers[0].Resources.Requests.Memory = "1Gi"
	if got := sumMemRequestMi(p); got != 1024 {
		t.Fatalf("want 1024, got %v", got)
	}
}

func TestOwnerKindAndName(t *testing.T) {
	var p k3sclient.PodItem
	p.Metadata.OwnerReferences = append(p.Metadata.OwnerReferences, struct {
		Kind string `json:"kind"`
		Name string `json:"name"`
	}{Kind: "Deployment", Name: "encaps-layer"})
	if ownerKind(p) != "Deployment" || ownerName(p) != "encaps-layer" {
		t.Fatalf("want Deployment/encaps-layer, got %s/%s", ownerKind(p), ownerName(p))
	}
	var bare k3sclient.PodItem
	if ownerKind(bare) != "" || ownerName(bare) != "" {
		t.Fatal("want empty owner for bare pod")
	}
}

func TestCpuUsedOnNodeAndMemUsedOnNode(t *testing.T) {
	var pods k3sclient.PodList
	var p k3sclient.PodItem
	p.Spec.NodeName = "n1"
	p.Spec.Containers = append(p.Spec.Containers, struct {
		Resources struct {
			Requests struct {
				CPU    string `json:"cpu"`
				Memory string `json:"memory"`
			} `json:"requests"`
		} `json:"resources"`
	}{})
	p.Spec.Containers[0].Resources.Requests.CPU = "1"
	p.Spec.Containers[0].Resources.Requests.Memory = "1Gi"
	pods.Items = append(pods.Items, p)

	if got := cpuUsedOnNode(&pods, "n1"); got != 1 {
		t.Fatalf("want cpu 1, got %v", got)
	}
	// memUsedOnNode 把 Mi 转 GB：1024 Mi = 1 GB
	if got := memUsedOnNode(&pods, "n1"); got != 1 {
		t.Fatalf("want mem 1 GB, got %v", got)
	}
}

// ---- k3sclient get/List ----

func TestK3sClientGetListNodesAndPods(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer tok123" {
			w.WriteHeader(401)
			return
		}
		switch r.URL.Path {
		case "/api/v1/nodes":
			_ = json.NewEncoder(w).Encode(k3sclient.NodeList{Items: []k3sclient.NodeItem{{}}})
		case "/api/v1/pods":
			_ = json.NewEncoder(w).Encode(k3sclient.PodList{Items: []k3sclient.PodItem{{}}})
		default:
			w.WriteHeader(404)
		}
	}))
	t.Cleanup(srv.Close)

	kc := filepath.Join(t.TempDir(), "kubeconfig")
	if err := writeKubeconfig(kc, srv.URL); err != nil {
		t.Fatal(err)
	}
	client, err := k3sclient.NewFromKubeconfig(kc)
	if err != nil {
		t.Fatalf("NewFromKubeconfig: %v", err)
	}
	nodes, err := client.ListNodes()
	if err != nil || len(nodes.Items) != 1 {
		t.Fatalf("ListNodes: %v %d", err, len(nodes.Items))
	}
	pods, err := client.ListPods()
	if err != nil || len(pods.Items) != 1 {
		t.Fatalf("ListPods: %v %d", err, len(pods.Items))
	}
}

func TestK3sClientGetNon200(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(500)
		_, _ = w.Write([]byte(`internal error`))
	}))
	t.Cleanup(srv.Close)

	kc := filepath.Join(t.TempDir(), "kubeconfig")
	if err := writeKubeconfig(kc, srv.URL); err != nil {
		t.Fatal(err)
	}
	client, err := k3sclient.NewFromKubeconfig(kc)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := client.ListNodes(); err == nil {
		t.Fatal("want error for non-200")
	}
}

func writeKubeconfig(path, serverURL string) error {
	cfg := fmt.Sprintf(`clusters:
- cluster:
    server: %s
  name: c
users:
- user:
    token: tok123
  name: u
contexts:
- context:
    cluster: c
    user: u
  name: ctx
current-context: ctx
`, serverURL)
	return os.WriteFile(filepath.Clean(path), []byte(cfg), 0o600)
}
