package handler

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/Levango7/DataEngineBDP/query-api/internal/k3sclient"
)

// ---------------------------------------------------------------------------
// PrometheusQueryClient
// ---------------------------------------------------------------------------

func covPromStub(t *testing.T, h http.HandlerFunc) *httptest.Server {
	t.Helper()
	srv := httptest.NewServer(h)
	t.Cleanup(srv.Close)
	return srv
}

func covVectorBody(v string) string {
	return "{\"status\":\"success\",\"data\":{\"resultType\":\"vector\",\"result\":[{\"metric\":{},\"value\":[1700000000,\"" + v + "\"]}]}}"
}

func TestCovQueryScalarSuccess(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/query" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		_, _ = w.Write([]byte(covVectorBody("42.5")))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	got, err := p.QueryScalar(context.Background(), "up")
	if err != nil || got != 42.5 {
		t.Fatalf("got=%v err=%v, want 42.5/nil", got, err)
	}
}

func TestCovQueryScalarEmptyResult(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"success","data":{"resultType":"vector","result":[]}}`))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	got, err := p.QueryScalar(context.Background(), "up")
	if err != nil || got != 0 {
		t.Fatalf("got=%v err=%v, want 0/nil", got, err)
	}
}

func TestCovQueryScalarNon200(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte("boom"))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "500") {
		t.Fatalf("want error containing 500, got %v", err)
	}
}

func TestCovQueryScalarBadJSON(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("not-json"))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "decode response") {
		t.Fatalf("want decode response error, got %v", err)
	}
}

func TestCovQueryScalarStatusError(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"error","error":"bad query"}`))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "bad query") {
		t.Fatalf("want status error, got %v", err)
	}
}

func TestCovQueryScalarUnexpectedValueType(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"success","data":{"resultType":"vector","result":[{"metric":{},"value":[1700000000,42.5]}]}}`))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "unexpected value type") {
		t.Fatalf("want unexpected value type error, got %v", err)
	}
}

func TestCovQueryScalarParseValueError(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(covVectorBody("not-a-number")))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "parse value") {
		t.Fatalf("want parse value error, got %v", err)
	}
}

func TestCovQueryScalarBadVector(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"success","data":"not-a-vector"}`))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "decode vector") {
		t.Fatalf("want decode vector error, got %v", err)
	}
}

func TestCovQueryScalarCallError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := srv.URL
	srv.Close()
	p := NewPrometheusQueryClient(url, time.Second)
	if _, err := p.QueryScalar(context.Background(), "up"); err == nil || !strings.Contains(err.Error(), "call prometheus") {
		t.Fatalf("want call prometheus error, got %v", err)
	}
}

func TestCovQueryOverview(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query().Get("query")
		v := "1"
		switch {
		case strings.Contains(q, "by (cluster)"):
			v = "2"
		case strings.Contains(q, "kube_node_info"):
			v = "10"
		case strings.Contains(q, "kube_node_status_condition"):
			v = "9"
		case strings.Contains(q, "http_server_requests"):
			v = "0.25"
		}
		_, _ = w.Write([]byte(covVectorBody(v)))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	clusters, total, ready, latency, err := p.QueryOverview(context.Background())
	if err != nil || clusters != 2 || total != 10 || ready != 9 || latency != 0.25 {
		t.Fatalf("got %d/%d/%d/%v err=%v", clusters, total, ready, latency, err)
	}
}

func TestCovQueryOverviewClusterError(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadGateway)
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	if _, _, _, _, err := p.QueryOverview(context.Background()); err == nil || !strings.Contains(err.Error(), "query cluster count") {
		t.Fatalf("want query cluster count error, got %v", err)
	}
}

func TestCovQueryOverviewLatencyFailureIsNonFatal(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query().Get("query")
		if strings.Contains(q, "http_server_requests") {
			_, _ = w.Write([]byte(`{"status":"error","error":"no data"}`))
			return
		}
		_, _ = w.Write([]byte(covVectorBody("1")))
	})
	p := NewPrometheusQueryClient(srv.URL, time.Second)
	clusters, total, ready, latency, err := p.QueryOverview(context.Background())
	if err != nil || clusters != 1 || total != 1 || ready != 1 || latency != 0 {
		t.Fatalf("got %d/%d/%d/%v err=%v", clusters, total, ready, latency, err)
	}
}

func TestCovPrometheusBaseURL(t *testing.T) {
	if got := NewPrometheusQueryClient("http://prom:9090/", time.Second).BaseURL(); got != "http://prom:9090" {
		t.Fatalf("BaseURL=%q", got)
	}
}

// ---------------------------------------------------------------------------
// AlertmanagerClient
// ---------------------------------------------------------------------------

func TestCovListAlertsSuccess(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		if !strings.HasPrefix(r.URL.Path, "/api/v2/alerts") {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		_, _ = w.Write([]byte(`[{"fingerprint":"fp1","labels":{"alertname":"HighCPU"},"annotations":{"summary":"s"},"startsAt":"2026-01-01T00:00:00Z","status":"firing","receiver":"sink"}]`))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	alerts, err := a.ListAlerts(context.Background())
	if err != nil || len(alerts) != 1 || alerts[0].Fingerprint != "fp1" || alerts[0].Labels["alertname"] != "HighCPU" {
		t.Fatalf("alerts=%+v err=%v", alerts, err)
	}
}

func TestCovListAlertsNon200(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte("down"))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	if _, err := a.ListAlerts(context.Background()); err == nil || !strings.Contains(err.Error(), "500") {
		t.Fatalf("want 500 error, got %v", err)
	}
}

func TestCovListAlertsBadJSON(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("not-json"))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	if _, err := a.ListAlerts(context.Background()); err == nil || !strings.Contains(err.Error(), "decode alerts") {
		t.Fatalf("want decode alerts error, got %v", err)
	}
}

func TestCovListAlertsCallError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := srv.URL
	srv.Close()
	a := NewAlertmanagerClient(url, time.Second)
	if _, err := a.ListAlerts(context.Background()); err == nil || !strings.Contains(err.Error(), "call alertmanager") {
		t.Fatalf("want call alertmanager error, got %v", err)
	}
}

func TestCovSilenceAlertSuccess(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || r.URL.Path != "/api/v2/silences" {
			t.Errorf("unexpected %s %s", r.Method, r.URL.Path)
		}
		var req SilenceRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Errorf("decode silence request: %v", err)
		}
		if len(req.Matchers) != 1 || req.Matchers[0].Name != "alertname" || req.Matchers[0].Value != "HighCPU" {
			t.Errorf("unexpected matchers: %+v", req.Matchers)
		}
		_, _ = w.Write([]byte(`{"silenceId":"sid-1"}`))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	id, err := a.SilenceAlert(context.Background(), "HighCPU", "tester", "investigating", time.Hour)
	if err != nil || id != "sid-1" {
		t.Fatalf("id=%q err=%v", id, err)
	}
}

func TestCovSilenceAlertNon200(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadGateway)
		_, _ = w.Write([]byte("bad"))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	if _, err := a.SilenceAlert(context.Background(), "x", "u", "c", time.Minute); err == nil || !strings.Contains(err.Error(), "502") {
		t.Fatalf("want 502 error, got %v", err)
	}
}

func TestCovSilenceAlertBadJSON(t *testing.T) {
	srv := covPromStub(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("not-json"))
	})
	a := NewAlertmanagerClient(srv.URL, time.Second)
	if _, err := a.SilenceAlert(context.Background(), "x", "u", "c", time.Minute); err == nil || !strings.Contains(err.Error(), "decode response") {
		t.Fatalf("want decode response error, got %v", err)
	}
}

func TestCovSilenceAlertCallError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := srv.URL
	srv.Close()
	a := NewAlertmanagerClient(url, time.Second)
	if _, err := a.SilenceAlert(context.Background(), "x", "u", "c", time.Minute); err == nil || !strings.Contains(err.Error(), "call alertmanager") {
		t.Fatalf("want call alertmanager error, got %v", err)
	}
}

func TestCovAlertmanagerBaseURL(t *testing.T) {
	if got := NewAlertmanagerClient("http://am:9093/", time.Second).BaseURL(); got != "http://am:9093" {
		t.Fatalf("BaseURL=%q", got)
	}
}

// ---------------------------------------------------------------------------
// cluster.go 纯函数
// ---------------------------------------------------------------------------

func TestCovParseMemoryGi(t *testing.T) {
	cases := map[string]float64{
		"":           0,
		"1Gi":        1,
		"512Mi":      0.5,
		"1048576Ki":  1,
		"1Ti":        1024,
		"1073741824": 1,
		"abc":        0,
		"1.5Gi":      1.5,
	}
	for in, want := range cases {
		if got := parseMemoryGi(in); got != want {
			t.Errorf("parseMemoryGi(%q)=%v want %v", in, got, want)
		}
	}
}

func TestCovNodeStatusAndRoles(t *testing.T) {
	var ready k3sclient.NodeItem
	if err := json.Unmarshal([]byte(`{"metadata":{"name":"n1","labels":{"node-role.kubernetes.io/control-plane":""}},"status":{"conditions":[{"type":"Ready","status":"True"}]}}`), &ready); err != nil {
		t.Fatal(err)
	}
	if nodeStatus(ready) != "ready" {
		t.Fatalf("nodeStatus=%s", nodeStatus(ready))
	}
	roles := nodeRoles(ready)
	if len(roles) != 1 || roles[0] != "control-plane" {
		t.Fatalf("roles=%v", roles)
	}

	var noRole k3sclient.NodeItem
	_ = json.Unmarshal([]byte(`{"metadata":{"name":"n2"}}`), &noRole)
	if nodeStatus(noRole) != "notReady" {
		t.Fatalf("nodeStatus=%s", nodeStatus(noRole))
	}
	if got := nodeRoles(noRole); len(got) != 1 || got[0] != "worker" {
		t.Fatalf("default roles=%v", got)
	}
}

func TestCovPodAggregations(t *testing.T) {
	raw := `{"items":[
	 {"metadata":{"name":"p1","namespace":"shuqing","ownerReferences":[{"kind":"ReplicaSet","name":"rs-1"}]},
	  "spec":{"nodeName":"node-a","containers":[{"resources":{"requests":{"cpu":"500m","memory":"512Mi"}}}]},
	  "status":{"phase":"Running","containerStatuses":[{"restartCount":2},{"restartCount":1}]}},
	 {"metadata":{"name":"p2","namespace":"shuqing"},
	  "spec":{"nodeName":"node-a","containers":[{"resources":{"requests":{"cpu":"1","memory":"1Gi"}}}]},
	  "status":{"phase":"Running"}},
	 {"metadata":{"name":"p3","namespace":"other"},
	  "spec":{"nodeName":"node-b","containers":[{"resources":{"requests":{"cpu":"250m","memory":"256Mi"}}}]},
	  "status":{"phase":"Pending"}}
	]}`
	var pods k3sclient.PodList
	if err := json.Unmarshal([]byte(raw), &pods); err != nil {
		t.Fatal(err)
	}
	if got := countPodsOnNode(&pods, "node-a"); got != 2 {
		t.Errorf("countPodsOnNode=%d", got)
	}
	if got := cpuUsedOnNode(&pods, "node-a"); got != 1.5 {
		t.Errorf("cpuUsedOnNode=%v", got)
	}
	if got := memUsedOnNode(&pods, "node-a"); got != 1.5 {
		t.Errorf("memUsedOnNode=%v", got)
	}
	if got := sumCPURequest(pods.Items[0]); got != 0.5 {
		t.Errorf("sumCPURequest=%v", got)
	}
	if got := sumMemRequestMi(pods.Items[0]); got != 512 {
		t.Errorf("sumMemRequestMi=%v", got)
	}
	if ownerKind(pods.Items[0]) != "ReplicaSet" || ownerName(pods.Items[0]) != "rs-1" {
		t.Errorf("owner=%s/%s", ownerKind(pods.Items[0]), ownerName(pods.Items[0]))
	}
	if ownerKind(pods.Items[1]) != "" || ownerName(pods.Items[1]) != "" {
		t.Errorf("owner should be empty")
	}
}
