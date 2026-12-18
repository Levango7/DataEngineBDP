package provider

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// newProviderServer 启动 mock 上游，按路径返回 OpenAI 兼容 JSON，
// 并记录最后一次请求的 method/path/Authorization。
func newProviderServer(t *testing.T) (*httptest.Server, *capturedReq) {
	t.Helper()
	cap := &capturedReq{}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		cap.method = r.Method
		cap.path = r.URL.Path
		cap.auth = r.Header.Get("Authorization")
		cap.custom = r.Header.Get("X-Custom-Auth")
		w.Header().Set("Content-Type", "application/json")
		switch r.URL.Path {
		case "/v1/chat/completions", "/chat/completions":
			fmt.Fprint(w, `{"id":"c1","object":"chat.completion","model":"m","choices":[{"index":0,"message":{"role":"assistant","content":"hi"},"finish_reason":"stop"}],"usage":{"prompt_tokens":1,"completion_tokens":2,"total_tokens":3}}`)
		case "/v1/embeddings", "/embeddings":
			fmt.Fprint(w, `{"object":"list","model":"e","data":[{"object":"embedding","index":0,"embedding":[0.1,0.2]}],"usage":{"prompt_tokens":1,"total_tokens":1}}`)
		case "/v1/models", "/models":
			fmt.Fprint(w, `{"data":[{"id":"gpt-4","object":"model","owned_by":"openai"}]}`)
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	t.Cleanup(srv.Close)
	return srv, cap
}

type capturedReq struct {
	method string
	path   string
	auth   string
	custom string
}

func TestOpenAIProvider(t *testing.T) {
	srv, cap := newProviderServer(t)
	p := NewOpenAIProvider(OpenAIConfig{Endpoint: srv.URL, APIKey: "sk-test"})
	ctx := context.Background()

	assert.Equal(t, "openai", p.Name())

	// ChatCompletion
	resp, err := p.ChatCompletion(ctx, ChatRequest{
		Model: "gpt-4", Messages: []Message{{Role: "user", Content: "hi"}},
	})
	require.NoError(t, err)
	require.Len(t, resp.Choices, 1)
	assert.Equal(t, "hi", resp.Choices[0].Message.Content)
	assert.Equal(t, http.MethodPost, cap.method)
	assert.Equal(t, "/v1/chat/completions", cap.path)
	assert.Equal(t, "Bearer sk-test", cap.auth)

	// Embeddings
	emb, err := p.Embeddings(ctx, EmbeddingRequest{Model: "text-embedding", Input: []string{"a"}})
	require.NoError(t, err)
	assert.Len(t, emb.Data, 1)
	assert.Equal(t, "/v1/embeddings", cap.path)

	// Models（已配置 → 不走 HTTP）
	pCfg := NewOpenAIProvider(OpenAIConfig{
		Endpoint: srv.URL,
		Models:   []ModelInfo{{ID: "m1"}},
	})
	models, err := pCfg.Models(ctx)
	require.NoError(t, err)
	assert.Len(t, models, 1)
	assert.Equal(t, "m1", models[0].ID)

	// Models（未配置 → 兜底 /v1/models）
	p2 := NewOpenAIProvider(OpenAIConfig{Endpoint: srv.URL})
	models, err = p2.Models(ctx)
	require.NoError(t, err)
	require.Len(t, models, 1)
	assert.Equal(t, "gpt-4", models[0].ID)

	// HealthCheck
	require.NoError(t, p.HealthCheck(ctx))

	// 参数校验
	_, err = p.ChatCompletion(ctx, ChatRequest{Messages: []Message{{Role: "user", Content: "x"}}})
	assert.ErrorIs(t, err, ErrInvalidRequest)
	_, err = p.ChatCompletion(ctx, ChatRequest{Model: "gpt-4"})
	assert.ErrorIs(t, err, ErrInvalidRequest)
	_, err = p.Embeddings(ctx, EmbeddingRequest{Model: "e"})
	assert.ErrorIs(t, err, ErrInvalidRequest)
}

func TestOpenAIProvider_DefaultEndpoint(t *testing.T) {
	p := NewOpenAIProvider(OpenAIConfig{})
	assert.Equal(t, "https://api.openai.com", p.cfg.endpoint)
}

func TestOpenAIProvider_UpstreamError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		fmt.Fprint(w, `boom`)
	}))
	defer srv.Close()

	p := NewOpenAIProvider(OpenAIConfig{Endpoint: srv.URL})
	_, err := p.ChatCompletion(context.Background(), ChatRequest{
		Model: "gpt-4", Messages: []Message{{Role: "user", Content: "hi"}},
	})
	require.Error(t, err)
	assert.ErrorIs(t, err, ErrUpstreamUnavailable)
}

func TestProviders_Compat(t *testing.T) {
	// 通义/文心/智谱 走无 /v1 前缀路径
	cases := []struct {
		name string
		ctor func(endpoint, key string) LLMProvider
		path string
	}{
		{"qianwen", func(e, k string) LLMProvider {
			return NewQianwenProvider(QianwenConfig{Endpoint: e, APIKey: k})
		}, "/chat/completions"},
		{"wenxin", func(e, k string) LLMProvider {
			return NewWenxinProvider(WenxinConfig{Endpoint: e, APIKey: k})
		}, "/chat/completions"},
		{"zhipu", func(e, k string) LLMProvider {
			return NewZhipuProvider(ZhipuConfig{Endpoint: e, APIKey: k})
		}, "/chat/completions"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			srv, cap := newProviderServer(t)
			p := tc.ctor(srv.URL, "key")
			ctx := context.Background()

			resp, err := p.ChatCompletion(ctx, ChatRequest{
				Model: "m", Messages: []Message{{Role: "user", Content: "hi"}},
			})
			require.NoError(t, err)
			assert.Equal(t, "hi", resp.Choices[0].Message.Content)
			assert.Equal(t, tc.path, cap.path)
			assert.Equal(t, "Bearer key", cap.auth)

			_, err = p.Embeddings(ctx, EmbeddingRequest{Model: "e", Input: []string{"a"}})
			require.NoError(t, err)

			require.NoError(t, p.HealthCheck(ctx))
			_, err = p.ChatCompletion(ctx, ChatRequest{Model: "m"})
			assert.ErrorIs(t, err, ErrInvalidRequest)
		})
	}
}

func TestProviders_DefaultEndpoints(t *testing.T) {
	assert.Equal(t,
		"https://dashscope.aliyuncs.com/compatible-mode/v1",
		NewQianwenProvider(QianwenConfig{}).cfg.endpoint)
	assert.Equal(t,
		"https://qianfan.baidubce.com/v2",
		NewWenxinProvider(WenxinConfig{}).cfg.endpoint)
	assert.Equal(t,
		"https://open.bigmodel.cn/api/paas/v4",
		NewZhipuProvider(ZhipuConfig{}).cfg.endpoint)
}

func TestBaseConfig_AuthHeaderDefaults(t *testing.T) {
	srv, cap := newProviderServer(t)
	cfg := baseConfig{name: "x", endpoint: srv.URL, apiKey: "k"}
	// authHeader 为空 → 默认 Authorization + Bearer
	require.NoError(t, cfg.doJSON(context.Background(),
		http.MethodGet, "/v1/models", nil, nil))
	assert.Equal(t, "Bearer k", cap.auth)

	// 自定义头 + 前缀
	cfg2 := baseConfig{
		name: "x", endpoint: srv.URL, apiKey: "k",
		authHeader: "X-Custom-Auth", authPrefix: "Token ",
	}
	require.NoError(t, cfg2.doJSON(context.Background(),
		http.MethodGet, "/v1/models", nil, nil))
	assert.Equal(t, "Token k", cap.custom)
}

func TestBaseConfig_ExtraHeaders(t *testing.T) {
	var got string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got = r.Header.Get("X-ZhipuAI-SDK")
		fmt.Fprint(w, `{}`)
	}))
	defer srv.Close()

	cfg := baseConfig{
		name: "x", endpoint: srv.URL, apiKey: "k",
		extraHeaders: map[string]string{"X-ZhipuAI-SDK": "v1"},
	}
	require.NoError(t, cfg.doJSON(context.Background(),
		http.MethodGet, "/v1/models", nil, nil))
	assert.Equal(t, "v1", got)
}

func TestBaseConfig_DecodeError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `not-json`)
	}))
	defer srv.Close()

	cfg := baseConfig{endpoint: srv.URL}
	var out ChatResponse
	err := cfg.doJSON(context.Background(), http.MethodPost, "/v1/chat/completions", nil, &out)
	require.Error(t, err)
	assert.Contains(t, err.Error(), "decode response")
}

func TestReadLimitedBody_OverLimit(t *testing.T) {
	r := strings.NewReader(strings.Repeat("a", 1024))
	_, err := readLimitedBody(r, 64)
	require.Error(t, err)
	assert.ErrorIs(t, err, ErrResponseBodyTooLarge)
}

func TestEstimateEmbeddingTokens(t *testing.T) {
	assert.Equal(t, 1, estimateEmbeddingTokens(nil))
	assert.Equal(t, 1, estimateEmbeddingTokens([]string{"ab"}))
	assert.Equal(t, 2, estimateEmbeddingTokens([]string{"abcdefgh"}))
}

func TestHealthCheck_Unreachable(t *testing.T) {
	cfg := baseConfig{endpoint: "http://127.0.0.1:1"}
	err := cfg.healthCheck(context.Background())
	require.Error(t, err)
	assert.ErrorIs(t, err, ErrUpstreamUnavailable)
}

func TestDoJSON_BadURL(t *testing.T) {
	cfg := baseConfig{endpoint: "http://127.0.0.1:1"}
	var out ChatResponse
	err := cfg.doJSON(context.Background(), http.MethodPost,
		"/v1/chat/completions", ChatRequest{Model: "m"}, &out)
	require.Error(t, err)
	assert.ErrorIs(t, err, ErrUpstreamUnavailable)
}

// JSON 序列化往返不回归。
func TestChatRequest_JSONRoundTrip(t *testing.T) {
	req := ChatRequest{Model: "m", Messages: []Message{{Role: "user", Content: "hi"}}}
	raw, err := json.Marshal(req)
	require.NoError(t, err)
	assert.Contains(t, string(raw), `"model":"m"`)
	assert.NotContains(t, string(raw), "tenantId")
}
