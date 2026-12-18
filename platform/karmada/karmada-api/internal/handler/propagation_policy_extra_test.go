package handler

import (
	"bytes"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"github.com/Levango7/DataEngineBDP/karmada-api/internal/model"
)

const ppBody = `{"name":"p1","namespace":"default","spec":{"resourceSelectors":[{"apiVersion":"v1","kind":"Deployment","name":"nginx"}]}}`

func newPPRouter(m *mockStore, withTenant bool) *gin.Engine {
	gin.SetMode(gin.TestMode)
	r := gin.New()
	grp := r.Group("/policies")
	if withTenant {
		grp.Use(func(c *gin.Context) { setTenant(c, "tenant-1"); c.Next() })
	}
	NewPropagationPolicyHandler(m).RegisterRoutes(grp)
	return r
}

func TestPPList_NoTenant_401(t *testing.T) {
	r := newPPRouter(&mockStore{db: map[string]*model.PropagationPolicy{}}, false)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/policies", nil))
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestPPList_NegativeOffset_Normalized(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}}
	require.NoError(t, m.CreatePropagationPolicy(&model.PropagationPolicy{Name: "p1", Namespace: "default", TenantID: "tenant-1"}))
	r := newPPRouter(m, true)

	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/policies?offset=-5", nil))
	require.Equal(t, http.StatusOK, w.Code)
	assert.Contains(t, w.Body.String(), `"offset":0`)
}

func TestPPList_StoreError_500(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}, listPPErr: errors.New("db down")}
	r := newPPRouter(m, true)

	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/policies", nil))
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}

func TestPPGet_NoTenant_401(t *testing.T) {
	r := newPPRouter(&mockStore{db: map[string]*model.PropagationPolicy{}}, false)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/policies/p1", nil))
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestPPGet_StoreError_500(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}, getPPErr: errors.New("db down")}
	r := newPPRouter(m, true)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/policies/p1?namespace=default", nil))
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}

func TestPPUpdate_NoTenant_401(t *testing.T) {
	r := newPPRouter(&mockStore{db: map[string]*model.PropagationPolicy{}}, false)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodPut, "/policies/p1?namespace=default", bytes.NewBufferString(ppBody)))
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestPPUpdate_InvalidBody_400(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}}
	r := newPPRouter(m, true)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodPut, "/policies/p1?namespace=default", bytes.NewBufferString(`{"spec":1}`)))
	assert.Equal(t, http.StatusBadRequest, w.Code)
}

func TestPPUpdate_GetStoreError_500(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}, getPPErr: errors.New("db down")}
	r := newPPRouter(m, true)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodPut, "/policies/p1?namespace=default", bytes.NewBufferString(ppBody)))
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}

func TestPPUpdate_StoreError_500(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}}
	require.NoError(t, m.CreatePropagationPolicy(&model.PropagationPolicy{Name: "p1", Namespace: "default", TenantID: "tenant-1"}))
	m.updatePPErr = errors.New("db down")

	r := newPPRouter(m, true)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodPut, "/policies/p1?namespace=default", bytes.NewBufferString(ppBody)))
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}

func TestPPDelete_NoTenant_401(t *testing.T) {
	r := newPPRouter(&mockStore{db: map[string]*model.PropagationPolicy{}}, false)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodDelete, "/policies/p1?namespace=default", nil))
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestPPDelete_StoreError_500(t *testing.T) {
	m := &mockStore{db: map[string]*model.PropagationPolicy{}, deletePPErr: errors.New("db down")}
	r := newPPRouter(m, true)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodDelete, "/policies/p1?namespace=default", nil))
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}
