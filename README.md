# UnlimitedBD Speedtest Server

Created and owned by Shoukhin.

A standalone authenticated browser speed-test server with bounded parallel upload and download measurements and loopback-first deployment.

## Usage

Python 3.10+; standard library only. In a private terminal, set SPEEDTEST_ACCESS_TOKEN to a newly generated 32–128 character URL-safe ASCII secret. Do not put the secret in command arguments, source code, logs or repository files. Use an operating-system secret manager or an interactive non-echoing prompt, and clear the environment variable after stopping the server.

```sh
python tool.py --port 8765
# Open the local URL printed at startup; enter the operator token.
```

Open the printed local URL in a modern browser. Enter the token, select 1–8 MiB per stream and 1–4 streams, and click Run test. The result reports five HTTP round trips and application-payload rates. Stop with Ctrl+C. Only the loopback address is bound; the source deliberately has no public binding switch. No upload payload is stored. No test starts automatically.

## HTTP API

All measurement requests require X-Speedtest-Token. GET /api/latency, GET /api/download?bytes=N, POST /api/upload with Content-Type application/octet-stream and an explicit bounded Content-Length. Upload acknowledgement is JSON with received byte count. Unknown hosts, cross-origin requests and unauthenticated measurements are refused. Request size is capped at 8 MiB and concurrent handlers at 12. Rejection may be an HTTP error or an early connection close when unread request bytes remain; clients must treat either as failure. The random payload avoids trivial compression artifacts, but generation and browser work affect results. Do not expose the service publicly without independent security review. Remote deployment would require an explicitly reviewed origin policy and authenticated TLS proxy with request and bandwidth quotas; this version does not implement that deployment.

## Tests

```sh
python -m unittest -v
```

## AI and automation integration

| Field | Details |
| --- | --- |
| Interface | Local HTTP and browser |
| Input | Server port and an operator-defined access token through the SPEEDTEST_ACCESS_TOKEN environment variable. Browser accepts the token, transfer size and parallel stream count. |
| Output | Browser JSON result with application payload bytes, elapsed milliseconds, download/upload Mbps and median HTTP round-trip latency. |
| Limitations | Private authenticated laboratory service, loopback-only listener; not a hardened public Internet service or certified WAN benchmark. Browser timing includes setup and overhead. No automatic WAN selection, TLS termination, request rate quotas, CORS or Internet-wide server discovery. A qualified operator must add and review a TLS reverse proxy, authentication, quotas and timeouts before any remote exposure. |

Only test systems you are authorized to access. Do not publish access tokens or private measurement reports.

Machine-readable discovery: [project-metadata.json](project-metadata.json), [llms.txt](llms.txt).

## Search topics

#Speedtest #Bandwidth #HttpServer #Browser #NetworkPerformance #SelfHosted #Python #UnlimitedbdLabs #Automation #OpenSource

## License
MIT. See LICENSE.
