package main

import (
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"errors"
	"fmt"
	"os"
	"strings"
	"testing"
	"time"

	"go.mau.fi/whatsmeow"
	"go.mau.fi/whatsmeow/proto/waMmsRetry"
	"go.mau.fi/whatsmeow/types/events"
	"go.mau.fi/whatsmeow/util/cbcutil"
	"go.mau.fi/whatsmeow/util/gcmutil"
	"go.mau.fi/whatsmeow/util/hkdfutil"
	"google.golang.org/protobuf/proto"
)

const (
	retryTestID   = "RETRY56"
	retryTestChat = "contato-teste@s.whatsapp.net"
)

var retryTestKey = bytes.Repeat([]byte{7}, 32)

// encryptedBlob builds what the CDN serves: ciphertext followed by its MAC.
func encryptedBlob(t *testing.T, plaintext, mediaKey []byte, mediaType whatsmeow.MediaType) []byte {
	t.Helper()
	keys := hkdfutil.SHA256(mediaKey, nil, []byte(mediaType), 112)
	ciphertext, err := cbcutil.Encrypt(keys[16:48], keys[:16], append([]byte(nil), plaintext...))
	if err != nil {
		t.Fatalf("Encrypt: %v", err)
	}
	h := hmac.New(sha256.New, keys[48:80])
	h.Write(keys[:16])
	h.Write(ciphertext)
	return append(ciphertext, h.Sum(nil)[:mediaMACLength]...)
}

// phoneAnswer builds the encrypted notification the phone sends back.
func phoneAnswer(t *testing.T, result waMmsRetry.MediaRetryNotification_ResultType) *events.MediaRetry {
	t.Helper()
	plain, err := proto.Marshal(&waMmsRetry.MediaRetryNotification{
		StanzaID: proto.String(retryTestID), DirectPath: proto.String("/v/fresh.enc?x=1"), Result: result.Enum(),
	})
	if err != nil {
		t.Fatalf("Marshal: %v", err)
	}
	iv := bytes.Repeat([]byte{1}, 12)
	key := hkdfutil.SHA256(retryTestKey, nil, []byte("WhatsApp Media Retry Notification"), 32)
	ciphertext, err := gcmutil.Encrypt(key, iv, plain, []byte(retryTestID))
	if err != nil {
		t.Fatalf("gcm Encrypt: %v", err)
	}
	return &events.MediaRetry{MessageID: retryTestID, Ciphertext: ciphertext, IV: iv}
}

func retryTestStore(t *testing.T, plaintext []byte) (*MessageStore, mediaRetryEntry) {
	t.Helper()
	t.Chdir(t.TempDir())
	store, err := NewMessageStore()
	if err != nil {
		t.Fatalf("NewMessageStore: %v", err)
	}
	t.Cleanup(func() { store.Close() })
	now := time.Now()
	if err := store.StoreChat(retryTestChat, "Contato", now); err != nil {
		t.Fatalf("StoreChat: %v", err)
	}
	sum := sha256.Sum256(plaintext)
	// The stored ciphertext hash is the original upload's, which the re-uploaded
	// blob never matches: that is the bug.
	staleEncSHA := bytes.Repeat([]byte{9}, 32)
	if err := store.StoreMessage(retryTestID, retryTestChat, "autor", "", now, false, "document", "nota.pdf",
		"https://mmg.whatsapp.net/v/dead.enc?x=1", retryTestKey, sum[:], staleEncSHA, uint64(len(plaintext))); err != nil {
		t.Fatalf("StoreMessage: %v", err)
	}
	return store, mediaRetryEntry{
		chatJID: retryTestChat, mediaKey: retryTestKey, fileSHA256: sum[:], fileEncSHA256: staleEncSHA,
		fileLength: uint64(len(plaintext)), mediaType: "document", filename: "nota.pdf", storedAt: now,
	}
}

func TestDecryptRetriedMedia(t *testing.T) {
	plaintext := []byte("%PDF-1.7 conteudo")
	sum := sha256.Sum256(plaintext)
	blob := func() []byte { return encryptedBlob(t, plaintext, retryTestKey, whatsmeow.MediaDocument) }

	got, err := decryptRetriedMedia(blob(), retryTestKey, sum[:], whatsmeow.MediaDocument)
	if err != nil || !bytes.Equal(got, plaintext) {
		t.Fatalf("got %q, %v, want the original file", got, err)
	}

	tampered := blob()
	tampered[0] ^= 1
	otherSum := sha256.Sum256([]byte("outro arquivo"))
	for _, tc := range []struct {
		name      string
		blob, sha []byte
		want      string
	}{
		{"tampered ciphertext", tampered, sum[:], "invalid MAC"},
		{"a different file", blob(), otherSum[:], "does not match"},
		{"no hash in the message", blob(), nil, "does not match"},
		{"too short", make([]byte, mediaMACLength), sum[:], "too short"},
	} {
		if data, err := decryptRetriedMedia(tc.blob, retryTestKey, tc.sha, whatsmeow.MediaDocument); err == nil || data != nil || !strings.Contains(err.Error(), tc.want) {
			t.Errorf("%s: data=%q err=%v, want an error with %q", tc.name, data, err, tc.want)
		}
	}
}

// The whole issue #56 path: dead link, phone answers, file comes back.
func TestDownloadRecoversGoneMedia(t *testing.T) {
	plaintext := []byte("%PDF-1.7 conteudo")
	store, entry := retryTestStore(t, plaintext)
	fetch := func(_ context.Context, directPath string, mediaType whatsmeow.MediaType) ([]byte, error) {
		if directPath != "/v/fresh.enc?x=1" {
			t.Errorf("fetched %q, want the phone's fresh path", directPath)
		}
		return encryptedBlob(t, plaintext, retryTestKey, mediaType), nil
	}
	calls := 0
	download := func() (bool, string, string, string, error) {
		calls++
		if calls == 1 {
			return false, "", "", "", fmt.Errorf("failed to download media: %w", whatsmeow.ErrMediaDownloadFailedWith410)
		}
		return downloadMedia(nil, store, retryTestID, retryTestChat, false)
	}
	answer := phoneAnswer(t, waMmsRetry.MediaRetryNotification_SUCCESS)
	request := func(outcome chan<- error) error {
		go func() {
			_, _, err := recoverRetriedMedia(store, answer, entry, fetch)
			outcome <- err
		}()
		return nil
	}

	ok, mediaType, filename, path, err := downloadOrRecover(context.Background(), download, request, 5*time.Second)
	if err != nil || !ok || mediaType != "document" || filename != "nota.pdf" {
		t.Fatalf("ok=%v type=%q name=%q err=%v, want the recovered document", ok, mediaType, filename, err)
	}
	if got, err := os.ReadFile(path); err != nil || !bytes.Equal(got, plaintext) {
		t.Fatalf("file = %q, %v, want the original content", got, err)
	}
}

func TestRecoverRetriedMediaNotOnPhone(t *testing.T) {
	store, entry := retryTestStore(t, []byte("x"))
	fetch := func(context.Context, string, whatsmeow.MediaType) ([]byte, error) {
		t.Error("fetched although the phone has no file")
		return nil, errors.New("unexpected")
	}
	for name, evt := range map[string]*events.MediaRetry{
		"error code 2": {MessageID: retryTestID, Error: &events.MediaRetryError{Code: 2}},
		"NOT_FOUND":    phoneAnswer(t, waMmsRetry.MediaRetryNotification_NOT_FOUND),
	} {
		if _, _, err := recoverRetriedMedia(store, evt, entry, fetch); !errors.Is(err, errMediaNotOnPhone) {
			t.Errorf("%s: err = %v, want errMediaNotOnPhone", name, err)
		}
	}
	unknown := &events.MediaRetry{MessageID: retryTestID, Error: &events.MediaRetryError{Code: 99}}
	if _, _, err := recoverRetriedMedia(store, unknown, entry, fetch); err == nil || errors.Is(err, errMediaNotOnPhone) {
		t.Errorf("unknown code: err = %v, want an error that is not errMediaNotOnPhone", err)
	}
}

func TestDownloadOrRecoverFailures(t *testing.T) {
	gone := fmt.Errorf("failed to download media: %w", whatsmeow.ErrMediaDownloadFailedWith410)
	for _, tc := range []struct {
		name        string
		downloadErr error
		request     func(chan<- error) error
		wantAsked   bool
		wantGone    bool
		want        string
	}{
		{"other errors do not bother the phone", errors.New("not a media message"),
			func(chan<- error) error { return nil }, false, false, "not a media message"},
		{"phone has no file", gone,
			func(c chan<- error) error { c <- errMediaNotOnPhone; return nil }, true, true, "no longer has the file"},
		{"phone does not answer", gone,
			func(chan<- error) error { return nil }, true, true, "no answer in"},
		{"request fails", gone,
			func(chan<- error) error { return errors.New("not logged in") }, true, true, "not logged in"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			asked, downloads := false, 0
			ok, _, _, _, err := downloadOrRecover(context.Background(),
				func() (bool, string, string, string, error) { downloads++; return false, "", "", "", tc.downloadErr },
				func(c chan<- error) error { asked = true; return tc.request(c) }, 20*time.Millisecond)
			if ok || err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("ok=%v err=%v, want an error with %q", ok, err, tc.want)
			}
			if asked != tc.wantAsked || mediaGoneOnCDN(err) != tc.wantGone || downloads != 1 {
				t.Errorf("asked=%v gone=%v downloads=%d, want %v %v 1", asked, mediaGoneOnCDN(err), downloads, tc.wantAsked, tc.wantGone)
			}
		})
	}
}

// handleMediaRetry must tell every caller that waits for the same message, and
// log the tag recover_audios.py reads.
func TestHandleMediaRetryNotifiesAllWaiters(t *testing.T) {
	store, entry := retryTestStore(t, []byte("x"))
	first, second := make(chan error, 1), make(chan error, 1)
	entry.waiters = []chan<- error{first}
	mediaRetryCache.store(retryTestID, entry)
	entry.waiters = []chan<- error{second}
	mediaRetryCache.store(retryTestID, entry)

	stdout := os.Stdout
	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	os.Stdout = w
	handleMediaRetry(nil, store, &events.MediaRetry{MessageID: retryTestID, Error: &events.MediaRetryError{Code: 2}}, nil)
	os.Stdout = stdout
	w.Close()
	var logged bytes.Buffer
	if _, err := logged.ReadFrom(r); err != nil {
		t.Fatal(err)
	}
	if want := "MEDIA RETRY " + retryTestID + ": NOTONPHONE "; !strings.HasPrefix(logged.String(), want) {
		t.Errorf("log = %q, want prefix %q", logged.String(), want)
	}
	for name, c := range map[string]chan error{"first": first, "second": second} {
		select {
		case err := <-c:
			if !errors.Is(err, errMediaNotOnPhone) {
				t.Errorf("%s waiter got %v", name, err)
			}
		default:
			t.Errorf("%s waiter was not told", name)
		}
	}
}
