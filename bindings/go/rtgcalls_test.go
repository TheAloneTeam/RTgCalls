package rtgcalls

import "testing"

func TestRTgCoreGoBinding(t *testing.T) {
	if Version() != "0.1.0" {
		t.Fatalf("unexpected version: %s", Version())
	}
	if AbiVersion() != 1 {
		t.Fatalf("unexpected ABI version: %d", AbiVersion())
	}
	rb, err := NewRingBuffer(32)
	if err != nil {
		t.Fatal(err)
	}
	defer rb.Close()

	n := rb.Write([]byte("hello-go"))
	if n != 8 || rb.Size() != 8 {
		t.Fatalf("unexpected write/size: n=%d size=%d", n, rb.Size())
	}
	out := rb.Read(8)
	if string(out) != "hello-go" {
		t.Fatalf("unexpected read: %q", string(out))
	}

	scaled := ScalePcm16Volume([]int16{1000, -1000}, 50)
	if scaled[0] != 500 || scaled[1] != -500 {
		t.Fatalf("unexpected scaled samples: %v", scaled)
	}
	if ComputeRmsLevel([]int16{1000, -1000}) <= 0 {
		t.Fatal("expected positive RMS")
	}
}
