package main

import (
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDiscoveryProof(t *testing.T) {
	key := []byte("discovery-test")
	const peers = "10.0.1.158:19184,10.0.1.160:19184"
	var first string
	control := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var q struct{ Nonce, Proof string }
		if r.Method != "POST" || r.URL.Path != "/_cluster/edge/webs" || json.NewDecoder(r.Body).Decode(&q) != nil || q.Proof != mac(key, "request:"+q.Nonce) {
			http.Error(w, "denied", 403)
			return
		}
		if first == "" {
			first = q.Nonce
		}
		json.NewEncoder(w).Encode(map[string]string{"peers": peers, "signature": mac(key, "response:"+first+":"+peers)})
	}))
	defer control.Close()
	host := strings.TrimPrefix(control.URL, "http://")
	if got, err := discover(host, key); err != nil || got != peers {
		t.Fatal(got, err)
	}
	if _, err := discover(host, key); err == nil {
		t.Fatal("replay accepted")
	}
	if _, err := discover(host, []byte("wrong")); err == nil {
		t.Fatal("incorrect credential accepted")
	}
	control.Close()
	if _, err := discover(host, key); err == nil {
		t.Fatal("offline Control reported a successful empty list")
	}
}

func TestDiscoveryDirectives(t *testing.T) {
	const reserved = "10.0.1.29:19180,10.0.1.29:19181"
	for _, peer := range []string{"10.0.1.29:19180", "127.0.0.1:90", "10.0.1.29:0", "8.8.8.8:80", "10.0.1.1:90;", "10.0.1.1:90,10.0.1.1:90", "10.0.1.1:90\ninclude evil;"} {
		if _, err := directives(peer, reserved); err == nil {
			t.Fatalf("accepted %q", peer)
		}
	}
	if generated, err := directives("10.0.1.160:19184", reserved); err != nil || string(generated) != "server 10.0.1.160:19184 max_fails=1 fail_timeout=10s;\n" {
		t.Fatal(string(generated), err)
	}
}

func TestChangeOnlyAndRollback(t *testing.T) {
	path := filepath.Join(t.TempDir(), "peers.conf")
	if err := os.WriteFile(path, nil, 0600); err != nil {
		t.Fatal(err)
	}
	count := 0
	reload := func() error { count++; return nil }
	offline := httptest.NewServer(http.NotFoundHandler())
	defer offline.Close()
	t.Setenv("EDGE_CONTROL", strings.TrimPrefix(offline.URL, "http://"))
	if synchronize(path, []byte("test"), reload) == nil {
		t.Fatal("healthy without a first authenticated snapshot")
	}
	data := []byte("old")
	for i := 0; i < 2; i++ {
		if err := update(path, data, reload); err != nil {
			t.Fatal(err)
		}
	}
	if count != 1 {
		t.Fatal("reloaded unchanged peers")
	}
	if err := synchronize(path, []byte("test"), reload); err != nil || count != 1 {
		t.Fatal("lost last valid snapshot while Control was unavailable")
	}
	if err := update(path, []byte("new"), func() error { return errors.New("invalid nginx configuration") }); err == nil {
		t.Fatal("failed reload accepted")
	}
	if got, err := os.ReadFile(path); err != nil || string(got) != "old" {
		t.Fatal("lost last working list")
	}
	empty, err := directives("", "")
	if err != nil || update(path, empty, reload) != nil || count != 2 {
		t.Fatal("no Web nodes left, but config still active")
	}
}
