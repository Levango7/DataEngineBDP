package k3sclient

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func newListTestClient(t *testing.T, h http.HandlerFunc) *Client {
	t.Helper()
	srv := httptest.NewServer(h)
	t.Cleanup(srv.Close)
	return &Client{server: srv.URL, token: "tok-1", http: srv.Client()}
}

func TestClientListNodesAndPods(t *testing.T) {
	c := newListTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		if got := r.Header.Get("Authorization"); got != "Bearer tok-1" {
			t.Errorf("Authorization=%q", got)
		}
		switch r.URL.Path {
		case "/api/v1/nodes":
			_, _ = w.Write([]byte(`{"items":[{"metadata":{"name":"n1","labels":{"node-role.kubernetes.io/control-plane":""}},"status":{"conditions":[{"type":"Ready","status":"True"}],"capacity":{"cpu":"4","memory":"8Gi"}}}]}`))
		case "/api/v1/pods":
			_, _ = w.Write([]byte(`{"items":[{"metadata":{"name":"p1","namespace":"default"},"spec":{"nodeName":"n1"},"status":{"phase":"Running"}}]}`))
		default:
			t.Errorf("unexpected path %s", r.URL.Path)
			w.WriteHeader(http.StatusNotFound)
		}
	})
	nodes, err := c.ListNodes()
	if err != nil || len(nodes.Items) != 1 || nodes.Items[0].Metadata.Name != "n1" {
		t.Fatalf("nodes=%+v err=%v", nodes, err)
	}
	if len(nodes.Items[0].Status.Conditions) != 1 || nodes.Items[0].Status.Conditions[0].Type != "Ready" {
		t.Fatalf("node conditions=%+v", nodes.Items[0].Status.Conditions)
	}
	pods, err := c.ListPods()
	if err != nil || len(pods.Items) != 1 || pods.Items[0].Metadata.Name != "p1" {
		t.Fatalf("pods=%+v err=%v", pods, err)
	}
	if pods.Items[0].Spec.NodeName != "n1" || pods.Items[0].Status.Phase != "Running" {
		t.Fatalf("pod fields=%+v", pods.Items[0])
	}
}

func TestClientGetUnauthorized(t *testing.T) {
	c := newListTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusUnauthorized)
		_, _ = w.Write([]byte("Unauthorized"))
	})
	if _, err := c.ListNodes(); err == nil || !strings.Contains(err.Error(), "401") {
		t.Fatalf("want 401 error, got %v", err)
	}
}

func TestClientGetNon200(t *testing.T) {
	c := newListTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte("kaboom"))
	})
	if _, err := c.ListPods(); err == nil || !strings.Contains(err.Error(), "500") {
		t.Fatalf("want 500 error, got %v", err)
	}
}

func TestClientGetInvalidJSON(t *testing.T) {
	c := newListTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("not-json"))
	})
	if _, err := c.ListNodes(); err == nil {
		t.Fatal("want json decode error")
	}
}

func TestClientGetRequestError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := srv.URL
	srv.Close()
	c := &Client{server: url, token: "t", http: srv.Client()}
	if _, err := c.ListNodes(); err == nil || !strings.Contains(err.Error(), "k8s API 请求失败") {
		t.Fatalf("want request error, got %v", err)
	}
}

func TestClientGetBadURL(t *testing.T) {
	c := &Client{server: "http://bad host:1", token: "t", http: &http.Client{}}
	if err := c.get("/api/v1/nodes", &NodeList{}); err == nil {
		t.Fatal("want request build error for invalid URL")
	}
}
