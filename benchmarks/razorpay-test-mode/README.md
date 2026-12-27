# One lost moment, one refund? Razorpay's own server, in its free test mode

**Not run against Razorpay yet.** Our other tests use practice servers. This one asks the real service,
and anybody with a free Razorpay account can run it. If you do, [tell us what you
got](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml), whatever it is.

[Razorpay's MCP server](https://github.com/razorpay/razorpay-mcp-server) has a `create_refund` with an
`idempotency_key`. [Razorpay's documentation](https://razorpay.com/docs/api/refunds/normal-refunds-idempotent)
says that a second request with the same key and the same body does not make a second refund. An agent
that asks again makes up a new key, or gives none. `stateguard guard` knows this server, and sends the
repeat with the first call's key.

`run.py` asks for refunds of the smallest amount, and after each request does what goes wrong in real
life:

| | What happens | What asks again |
|---|---|---|
| **restarted** | The refund is made. Then the job is killed, with its MCP server. | The same job, started again. |
| **impatient** | The answer takes longer than the client waits (0.2 s here). | The client. |

Each is done with and without StateGuard. The refunds are then counted at Razorpay, never from what a
call answered. No model is involved: the second call is the one an agent makes when nothing stops it.
[restarted-job](../restarted-job/README.md) shows how often real agents do.

## Run it

You need Docker and Python 3.11 or newer. It costs nothing: [test mode](https://razorpay.com/docs/payments/dashboard/test-live-modes/)
is open as soon as you have signed up, and no real money is used in it. `run.py` refuses keys that are
not test keys.

1. In the Razorpay Dashboard, switch to **Test Mode**. Under **Account & Settings → API Keys**, generate a
   key.
2. Under **Payment Links**, create a link for ₹500. Open it in your browser, pay with a
   [test card](https://razorpay.com/docs/payments/payments/test-card-details/) and choose **Success**.
   Copy the payment's id (`pay_...`) from **Transactions**.
3. Run:

   ```bash
   pip install "sguard>=0.4.0"
   export RAZORPAY_KEY_ID=rzp_test_... RAZORPAY_KEY_SECRET=...
   python run.py --payment pay_...
   ```

Ten trials of each kind make at most 80 refunds of ₹1. The table comes at the end, and `results.jsonl`
has every trial with the number of its refunds.

## Checked without an account

[stand-in/razorpay-mcp-server](stand-in/razorpay-mcp-server) has the same two tools and does what the
documentation says of the key. It shows that `run.py` works, and nothing about Razorpay:

```bash
export RAZORPAY_KEY_ID=rzp_test_standin STAND_IN_LEDGER=/tmp/ledger.sqlite
python run.py --payment pay_1 --server stand-in/razorpay-mcp-server
```

| with the stand-in, 2026-12-27 | trials | refunded once | refunded twice |
|---|---|---|---|
| restarted, without StateGuard | 10 | 0 | 10 |
| restarted, `stateguard guard` | 10 | 10 | 0 |
| impatient, without StateGuard | 10 | 0 | 10 |
| impatient, `stateguard guard` | 10 | 10 | 0 |

## What it cannot show

- How often this happens. Every trial has one of the two faults, on purpose.
- What a refund in live mode does. The key is Razorpay's, and test mode is a replica, but it is not the
  real thing.
- The hosted server, `mcp.razorpay.com`: it has no refund tool.
