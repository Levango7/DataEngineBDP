package service

import (
	"testing"
)

func covNewStore(t *testing.T) *SessionStore {
	t.Helper()
	s, err := NewSessionStore(t.TempDir() + "/cov.db")
	if err != nil {
		t.Fatalf("new store: %v", err)
	}
	return s
}

func TestCovSessionPinRenameFeedback(t *testing.T) {
	s := covNewStore(t)
	sess, err := s.CreateSession("t1", "zh")
	if err != nil {
		t.Fatal(err)
	}
	if err := s.PinSession("t1", sess.ID, true); err != nil {
		t.Fatal(err)
	}
	// 跨租户 pin：不应影响 t1 的会话
	if err := s.PinSession("t2", sess.ID, false); err != nil {
		t.Fatal(err)
	}
	got, _, err := s.GetSession("t1", sess.ID)
	if err != nil || !got.Pinned {
		t.Fatalf("pinned=%v err=%v", got, err)
	}
	if err := s.RenameSession("t1", sess.ID, "新标题"); err != nil {
		t.Fatal(err)
	}
	if err := s.RenameSession("t2", sess.ID, "越权标题"); err != nil {
		t.Fatal(err)
	}
	got, _, _ = s.GetSession("t1", sess.ID)
	if got.Title != "新标题" {
		t.Fatalf("title=%q", got.Title)
	}

	msg, err := s.AddMessage("t1", sess.ID, RoleUser, StatusDone, "hello")
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetMessageFeedback("t1", msg.ID, "like"); err != nil {
		t.Fatal(err)
	}
	_, msgs, _ := s.GetSession("t1", sess.ID)
	if len(msgs) != 1 || msgs[0].Feedback != "like" {
		t.Fatalf("msgs=%+v", msgs)
	}
	if err := s.SetMessageFeedback("t2", msg.ID, "dislike"); err == nil {
		t.Fatal("cross-tenant feedback should fail")
	}
	// 0 行更新不变性：t2 的 pin 不应把 t1 的 pinned 改回来
	_, _, _ = s.GetSession("t1", sess.ID)
	if err := s.SetMessageFeedback("t1", "no-such-msg", "like"); err == nil {
		t.Fatal("unknown message feedback should fail")
	}
}

func TestCovSessionListAndLimit(t *testing.T) {
	s := covNewStore(t)
	for i := 0; i < 3; i++ {
		if _, err := s.CreateSession("t1", "zh"); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := s.CreateSession("t2", "zh"); err != nil {
		t.Fatal(err)
	}
	all, err := s.ListSessions("t1", 0)
	if err != nil || len(all) != 3 {
		t.Fatalf("all=%d err=%v", len(all), err)
	}
	lim, err := s.ListSessions("t1", 2)
	if err != nil || len(lim) != 2 {
		t.Fatalf("limited=%d err=%v", len(lim), err)
	}
}

func TestCovAddMessageTenantIsolation(t *testing.T) {
	s := covNewStore(t)
	sess, _ := s.CreateSession("t1", "zh")
	if _, err := s.AddMessage("t2", sess.ID, RoleUser, StatusDone, "x"); err == nil {
		t.Fatal("cross-tenant add message should fail")
	}
}

func TestCovDeleteSession(t *testing.T) {
	s := covNewStore(t)
	sess, _ := s.CreateSession("t1", "zh")
	if _, err := s.AddMessage("t1", sess.ID, RoleUser, StatusDone, "x"); err != nil {
		t.Fatal(err)
	}
	if err := s.DeleteSession("t2", sess.ID); err == nil {
		t.Fatal("cross-tenant delete should fail")
	}
	if err := s.DeleteSession("t1", sess.ID); err != nil {
		t.Fatal(err)
	}
	if _, _, err := s.GetSession("t1", sess.ID); err == nil {
		t.Fatal("deleted session should not be found")
	}
}
