# -*- coding: utf-8 -*-
"""PyInstaller runtime hook for the PII Shield bundle.

Historical note: an earlier version of this hook called
`spacy.util.set_data_path()` to redirect spaCy's data directory into _MEIPASS.
That function does NOT exist in spaCy 3.8 (it was removed/renamed years ago),
and calling it raised AttributeError. Worse, the fallback `sys.stderr.write()`
also crashed because `sys.stderr is None` under PyInstaller `--noconsole`
(windowed) mode.

Investigation (oracle P5 review) confirmed this redirect was never necessary:
the spaCy model packages (`tr_core_news_lg`, `en_core_web_sm`) load via
`importlib` from the bundle, NOT through spaCy's internal data-path lookup.
`collect_all('tr_core_news_lg')` + `collect_all('spacy')` in the spec already
bundle everything the model loader needs.

Therefore: this hook is now a no-op. It exists only to (a) guarantee a
runtime hook file is present if a future spaCy version reintroduces the
need for an explicit data-path redirect, and (b) document the reasoning so
nobody re-adds the broken call.

Refs:
  - https://github.com/josh-cooper/spacy-pyinstaller (outdated workaround)
  - https://pyinstaller.org/en/stable/hooks.html#run-time-hooks
"""
import sys

# Only meaningful inside a PyInstaller bundle. Outside (dev mode), this file
# is never imported by anything.
if not getattr(sys, 'frozen', False):
    raise SystemExit  # not an error -- just don't run hook logic in dev mode
