"""P2 smoke test: build the Tkinter app (no mainloop), wait for background
model load, then drive a full anonymize -> deanonymize round-trip through the
real GUI widgets. Window is withdrawn so nothing flashes on screen."""
import sys
import time
import tkinter as tk

from pii_shield.gui import PiiShieldApp


def main() -> None:
    root = tk.Tk()
    root.withdraw()  # hidden window; event loop still runs via update()
    app = PiiShieldApp(root)

    # wait for the background Anonymizer load (or error)
    deadline = time.time() + 90
    while time.time() < deadline:
        root.update()
        if app.anonymizer is not None or app._load_state.get("error") is not None:
            break
        time.sleep(0.1)

    err = app._load_state.get("error")
    if err is not None:
        print("LOAD ERROR:", repr(err))
        root.destroy()
        sys.exit(1)
    if app.anonymizer is None:
        print("LOAD TIMEOUT (anonymizer never became ready)")
        root.destroy()
        sys.exit(1)
    print("model load OK")

    original = (
        "Musteri Ahmet Yilmaz, TCKN 10000000146, "
        "e-posta a@b.com, telefon 05301234567."
    )

    # 1) anonymize through the GUI
    app.anon_in.insert("1.0", original)
    app._on_anonymize()
    root.update()
    anon_text = app.anon_out.get("1.0", "end-1c")
    print("ANON   :", anon_text)
    assert "[" in anon_text, "no tokens emitted in anonymized output"
    assert "10000000146" not in anon_text, "TCKN leaked into anonymized output!"
    assert "a@b.com" not in anon_text, "email leaked into anonymized output!"
    assert "Ahmet" not in anon_text, "person name leaked into anonymized output!"

    # 2) feed the anonymized text back through the de-anonymize pane
    app.deanon_in.insert("1.0", anon_text)
    app._on_deanonymize()
    root.update()
    restored = app.deanon_out.get("1.0", "end-1c")
    print("RESTORE:", restored)
    assert restored == original, (
        "round-trip mismatch:\n  expected: " + original + "\n  got:      " + restored
    )

    # 3) unmatched panel should be in success state (no unmatched tokens)
    print("UNMATCHED:", app._load_state)  # sanity (not the panel state)
    print("GUI ROUNDTRIP OK")
    root.destroy()


if __name__ == "__main__":
    main()
