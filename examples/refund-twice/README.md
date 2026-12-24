# One refund, paid twice

A customer is owed Rs 4999. The refund server saves the refund, but its reply is slow. The agent
gives up after two seconds and asks again, with a new idempotency key.

```bash
pip install 'sguard[mcp]>=0.2.1'
python examples/refund-twice/demo.py                 # Rs 9998 refunded
python examples/refund-twice/demo.py --stateguard    # Rs 4999 refunded
```

With `--stateguard`, the agent and the server are the same; `stateguard relay stdio` runs between
them with `--hold-resends 60` and one declaration, in `effects.json`:

```json
{"tools": [{"name": "refund_order", "effect": "non_idempotent", "resend_key": "idempotency_key"}]}
```

StateGuard sees the same refund asked for again and sends it with the first try's key, so the
server recognises it and the agent gets the first refund's confirmation.

The agent is a script, not a model, and the server is a practice one. `resend_key` works only where
the server honours the key: see [benchmarks/oncecall](../../benchmarks/oncecall/README.md) for what
happens where it does not.
