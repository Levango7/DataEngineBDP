package store

import (
	"testing"

	"github.com/glebarez/sqlite"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"gorm.io/gorm"

	"github.com/Levango7/DataEngineBDP/karmada-api/internal/model"
)

func newTestDB(t *testing.T) *gorm.DB {
	t.Helper()
	db, err := gorm.Open(sqlite.Open("file:"+t.Name()+"?mode=memory&cache=shared"), &gorm.Config{})
	require.NoError(t, err)
	require.NoError(t, db.AutoMigrate(&model.PropagationPolicy{}))
	return db
}

func samplePP(tenant, ns, name string) *model.PropagationPolicy {
	return &model.PropagationPolicy{
		Name:      name,
		Namespace: ns,
		TenantID:  tenant,
		Spec:      `{"placement":{}}`,
	}
}

func TestCreatePropagationPolicy(t *testing.T) {
	db := newTestDB(t)
	s := NewGormStore(db)

	pp := samplePP("t1", "default", "pp-1")
	require.NoError(t, s.CreatePropagationPolicy(pp))
	assert.NotZero(t, pp.ID)

	err := s.CreatePropagationPolicy(samplePP("t1", "default", "pp-1"))
	require.Error(t, err)
	assert.ErrorIs(t, err, ErrAlreadyExists)
}

func TestGetPropagationPolicy(t *testing.T) {
	db := newTestDB(t)
	s := NewGormStore(db)

	require.NoError(t, s.CreatePropagationPolicy(samplePP("t1", "default", "pp-1")))

	got, err := s.GetPropagationPolicy("t1", "default", "pp-1")
	require.NoError(t, err)
	assert.Equal(t, "pp-1", got.Name)

	_, err = s.GetPropagationPolicy("t1", "default", "nope")
	assert.ErrorIs(t, err, ErrNotFound)

	// 多租户隔离：其他租户不可见。
	_, err = s.GetPropagationPolicy("t2", "default", "pp-1")
	assert.ErrorIs(t, err, ErrNotFound)
}

func TestListPropagationPolicies(t *testing.T) {
	db := newTestDB(t)
	s := NewGormStore(db)

	require.NoError(t, s.CreatePropagationPolicy(samplePP("t1", "ns-a", "pp-1")))
	require.NoError(t, s.CreatePropagationPolicy(samplePP("t1", "ns-a", "pp-2")))
	require.NoError(t, s.CreatePropagationPolicy(samplePP("t1", "ns-b", "pp-3")))
	require.NoError(t, s.CreatePropagationPolicy(samplePP("t2", "ns-a", "pp-4")))

	all, total, err := s.ListPropagationPolicies("t1", "", 100, 0)
	require.NoError(t, err)
	assert.Equal(t, int64(3), total)
	assert.Len(t, all, 3)

	nsOnly, total, err := s.ListPropagationPolicies("t1", "ns-a", 100, 0)
	require.NoError(t, err)
	assert.Equal(t, int64(2), total)
	assert.Len(t, nsOnly, 2)

	// 分页：limit=1 offset=1 → 第二页 1 条。
	page, total, err := s.ListPropagationPolicies("t1", "", 1, 1)
	require.NoError(t, err)
	assert.Equal(t, int64(3), total)
	assert.Len(t, page, 1)

	// 偏移超出范围 → 空结果。
	empty, total, err := s.ListPropagationPolicies("t1", "", 1, 100)
	require.NoError(t, err)
	assert.Equal(t, int64(3), total)
	assert.Empty(t, empty)
}

func TestUpdatePropagationPolicy(t *testing.T) {
	db := newTestDB(t)
	s := NewGormStore(db)

	pp := samplePP("t1", "default", "pp-1")
	require.NoError(t, s.CreatePropagationPolicy(pp))

	pp.Status = `{"state":"ready"}`
	require.NoError(t, s.UpdatePropagationPolicy(pp))

	got, err := s.GetPropagationPolicy("t1", "default", "pp-1")
	require.NoError(t, err)
	assert.Equal(t, `{"state":"ready"}`, got.Status)
}

func TestDeletePropagationPolicy(t *testing.T) {
	db := newTestDB(t)
	s := NewGormStore(db)

	require.NoError(t, s.CreatePropagationPolicy(samplePP("t1", "default", "pp-1")))

	require.NoError(t, s.DeletePropagationPolicy("t1", "default", "pp-1"))

	_, err := s.GetPropagationPolicy("t1", "default", "pp-1")
	assert.ErrorIs(t, err, ErrNotFound)

	err = s.DeletePropagationPolicy("t1", "default", "pp-1")
	assert.ErrorIs(t, err, ErrNotFound)
}
