package main

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"errors"
	"fmt"
	"time"

	"go.mau.fi/whatsmeow"
	"go.mau.fi/whatsmeow/proto/waMmsRetry"
	"go.mau.fi/whatsmeow/types/events"
	"go.mau.fi/whatsmeow/util/cbcutil"
	"go.mau.fi/whatsmeow/util/hkdfutil"
)

// mediaRetryTimeout is how long a download waits for the phone to answer a
// media retry. The answer usually takes 1-4 s; a phone that is offline never
// answers.
const mediaRetryTimeout = 20 * time.Second

// errMediaNotOnPhone means the phone answered the retry but cannot supply the
// file. It is a definitive answer, unlike a local failure.
var errMediaNotOnPhone = errors.New("the phone no longer has the file")

// mediaMACLength is the size of the truncated HMAC WhatsApp appends to every
// encrypted media blob.
const mediaMACLength = 10

// errRetriedMediaUnreadable means the phone re-uploaded a copy that is not
// encrypted with the message's media key. The answer carries no other key.
var errRetriedMediaUnreadable = errors.New("the phone sent a copy that this message's key cannot open; ask the sender to attach the file again from their device")

// decryptRetriedMedia authenticates and decrypts a blob the phone re-uploaded.
//
// Only the MAC is checked. Key and IV both come from the media key, so the same
// file always encrypts to the same bytes: a copy that differs from the message's
// FileEncSHA256 is either another rendition of the file under the same key,
// which whatsmeow refuses and the MAC accepts, or a copy under another key,
// which nothing here can open. Two Android phones gave only the second kind
// (issue #56).
func decryptRetriedMedia(blob, mediaKey []byte, mediaType whatsmeow.MediaType) ([]byte, error) {
	if len(blob) <= mediaMACLength {
		return nil, fmt.Errorf("re-uploaded media is too short: %d bytes", len(blob))
	}
	keys := hkdfutil.SHA256(mediaKey, nil, []byte(mediaType), 112)
	iv, cipherKey, macKey := keys[:16], keys[16:48], keys[48:80]
	ciphertext, mac := blob[:len(blob)-mediaMACLength], blob[len(blob)-mediaMACLength:]

	h := hmac.New(sha256.New, macKey)
	h.Write(iv)
	h.Write(ciphertext)
	if !hmac.Equal(h.Sum(nil)[:mediaMACLength], mac) {
		return nil, errRetriedMediaUnreadable
	}
	data, err := cbcutil.Decrypt(cipherKey, iv, ciphertext)
	if err != nil {
		return nil, fmt.Errorf("failed to decrypt re-uploaded media: %w", err)
	}
	return data, nil
}

// fetchRawMedia downloads the still-encrypted blob at directPath.
type fetchRawMedia func(ctx context.Context, directPath string, mediaType whatsmeow.MediaType) ([]byte, error)

// clientRawMedia fetches with whatsmeow. Without hashes or key the library
// returns the body untouched, which decryptRetriedMedia then verifies.
func clientRawMedia(client *whatsmeow.Client) fetchRawMedia {
	return func(ctx context.Context, directPath string, mediaType whatsmeow.MediaType) ([]byte, error) {
		return client.DownloadMediaWithPath(ctx, directPath, nil, nil, nil, mediaType, "", true)
	}
}

// recoverRetriedMedia turns the phone's answer to a media retry into a file on
// disk. The error wraps errMediaNotOnPhone when the phone has no file to give.
func recoverRetriedMedia(messageStore *MessageStore, evt *events.MediaRetry, entry mediaRetryEntry, fetch fetchRawMedia) (path string, size int, err error) {
	retryData, err := whatsmeow.DecryptMediaRetryNotification(evt, entry.mediaKey)
	if errors.Is(err, whatsmeow.ErrMediaNotAvailableOnPhone) {
		return "", 0, errMediaNotOnPhone
	} else if err != nil {
		return "", 0, fmt.Errorf("decrypt failed: %w", err)
	}
	if retryData.GetResult() != waMmsRetry.MediaRetryNotification_SUCCESS {
		return "", 0, fmt.Errorf("%w (%s)", errMediaNotOnPhone, retryData.GetResult())
	}

	var waMediaType whatsmeow.MediaType
	switch entry.mediaType {
	case "image":
		waMediaType = whatsmeow.MediaImage
	case "video":
		waMediaType = whatsmeow.MediaVideo
	case "audio":
		waMediaType = whatsmeow.MediaAudio
	case "document":
		waMediaType = whatsmeow.MediaDocument
	default:
		return "", 0, fmt.Errorf("unsupported media type %q", entry.mediaType)
	}

	blob, err := fetch(context.Background(), retryData.GetDirectPath(), waMediaType)
	if err != nil {
		return "", 0, fmt.Errorf("download with fresh path failed: %w", err)
	}
	data, err := decryptRetriedMedia(blob, entry.mediaKey, waMediaType)
	if err != nil {
		return "", 0, err
	}
	path, err = writeRecoveredMedia(messageStore, evt.MessageID, entry.chatJID, entry.filename, data)
	if err != nil {
		return "", 0, err
	}
	return path, len(data), nil
}

// downloadFunc is downloadMedia with its arguments bound.
type downloadFunc func() (success bool, mediaType, filename, path string, err error)

// downloadOrRecover downloads, and when the CDN says the media is gone asks the
// phone to re-upload it before giving up (issue #56). That is not only about
// old messages: a sender who forwards a file reuses its earlier upload, so a
// message can arrive already pointing at an expired link, and sending the file
// again brings the same link.
//
// request sends the retry and registers the channel that gets its outcome. On
// success the file is on disk, so the second download is a cache hit and
// repeats the revoked check. A failed recovery keeps the CDN error in the
// chain, so mediaGoneOnCDN still reports it.
func downloadOrRecover(ctx context.Context, download downloadFunc, request func(chan<- error) error, timeout time.Duration) (bool, string, string, string, error) {
	ok, mediaType, filename, path, err := download()
	if !mediaGoneOnCDN(err) {
		return ok, mediaType, filename, path, err
	}

	// Buffered: the handler must not block on a caller that stopped waiting.
	outcome := make(chan error, 1)
	retryErr := request(outcome)
	if retryErr == nil {
		timer := time.NewTimer(timeout)
		defer timer.Stop()
		select {
		case retryErr = <-outcome:
		case <-timer.C:
			// The request stays pending: a late answer still writes the file.
			retryErr = fmt.Errorf("no answer in %s, the phone may be offline; try again later", timeout)
		case <-ctx.Done():
			retryErr = ctx.Err()
		}
	}
	if retryErr != nil {
		return false, "", "", "", fmt.Errorf("%w; tried to get it re-uploaded by the phone: %v", err, retryErr)
	}
	return download()
}
