package main

import "testing"

// Issue #55: on Windows with Excel, the registry maps .csv to
// application/vnd.ms-excel and the recipient got report.csv.xls.
func TestDocumentMimeTypeFixedTable(t *testing.T) {
	cases := map[string]string{
		"csv":  "text/csv",
		"txt":  "text/plain",
		"json": "application/json",
		"xml":  "application/xml",
		"md":   "text/markdown",
		"pdf":  "application/pdf",
	}
	for ext, want := range cases {
		if got := documentMimeType(ext); got != want {
			t.Errorf("documentMimeType(%q) = %q, want %q", ext, got, want)
		}
	}
}

func TestDocumentMimeTypeUnknownFallsBackToOctetStream(t *testing.T) {
	if got := documentMimeType("zzqqunknownext"); got != "application/octet-stream" {
		t.Errorf("documentMimeType(unknown) = %q, want application/octet-stream", got)
	}
}
