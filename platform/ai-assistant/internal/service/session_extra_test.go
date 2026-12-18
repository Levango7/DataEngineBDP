package service

import (
	"fmt"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"gorm.io/gorm"
)

func newIsoStore(t *testing.T) *SessionStore {
	t.Helper()
	s, err := NewSessionStore(fmt.Sprintf("file:%s?mode=memory&cache=shared", t.Name()))
	require.NoError(t, err)
	return s
}

func TestSessionStore_PinRenameFeedback(t *testing.T) {
	store := newIsoStore(t)
	const tenant = "tenant-x"
	sess, err := store.CreateSession(tenant, "zh")
	require.NoError(t, err)

	require.NoError(t, store.PinSession(tenant, sess.ID, true))
	got, _, err := store.GetSession(tenant, sess.ID)
	require.NoError(t, err)
	assert.True(t, got.Pinned)

	require.NoError(t, store.RenameSession(tenant, sess.ID, "新标题"))
	got, _, err = store.GetSession(tenant, sess.ID)
	require.NoError(t, err)
	assert.Equal(t, "新标题", got.Title)

	msg, err := store.AddMessage(tenant, sess.ID, RoleUser, StatusDone, "hi")
	require.NoError(t, err)
	require.NoError(t, store.SetMessageFeedback(tenant, msg.ID, "like"))
	_, msgs, err := store.GetSession(tenant, sess.ID)
	require.NoError(t, err)
	require.Len(t, msgs, 1)
	assert.Equal(t, "like", msgs[0].Feedback)
}

func TestSessionStore_CrossTenantIsolation(t *testing.T) {
	store := newIsoStore(t)
	sess, err := store.CreateSession("tenant-a", "zh")
	require.NoError(t, err)
	msg, err := store.AddMessage("tenant-a", sess.ID, RoleUser, StatusDone, "hi")
	require.NoError(t, err)

	// 读：跨租户不可见
	_, _, err = store.GetSession("tenant-b", sess.ID)
	assert.Error(t, err)

	// 写：跨租户操作返回 nil 但 0 行生效，会话内容不变
	assert.NoError(t, store.PinSession("tenant-b", sess.ID, true))
	assert.NoError(t, store.RenameSession("tenant-b", sess.ID, "x"))
	assert.Error(t, store.SetMessageFeedback("tenant-b", msg.ID, "like"))
	assert.Error(t, store.DeleteSession("tenant-b", sess.ID))

	got, _, err := store.GetSession("tenant-a", sess.ID)
	require.NoError(t, err)
	assert.False(t, got.Pinned)
	assert.Equal(t, "新会话", got.Title)
}

func TestSessionStore_AddMessage_CrossTenantRejected(t *testing.T) {
	store := newIsoStore(t)
	sess, err := store.CreateSession("tenant-a", "zh")
	require.NoError(t, err)

	_, err = store.AddMessage("tenant-b", sess.ID, RoleUser, StatusDone, "hi")
	assert.ErrorIs(t, err, gorm.ErrRecordNotFound)
}

func TestSessionStore_ListSessions_LimitDefault(t *testing.T) {
	store := newIsoStore(t)
	for i := 0; i < 3; i++ {
		_, err := store.CreateSession("tenant-l", "zh")
		require.NoError(t, err)
	}

	list, err := store.ListSessions("tenant-l", 0)
	require.NoError(t, err)
	assert.Len(t, list, 3)

	other, err := store.ListSessions("tenant-other", 0)
	require.NoError(t, err)
	assert.Empty(t, other)
}
